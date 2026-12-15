"""The queue worker of gvoice: `grun.worker.Worker` plus the four kinds of job that are gvoice's (R3, D-9).

grun does the generic part: one worker per data folder (``<data>/worker.lock``), recovery of the entries a dead worker
left, signals (SIGTERM and SIGHUP end the worker through `SystemExit`), the machine lock (``<state>/gpu.lock``, D8), the
eviction of Ollama (D-7; ``engine.ollama`` and ``engine.ollamaUrl`` of the machine profile, ``GRUN_OLLAMA_URL``), the
wait for ``minFreeMemoryMb`` (D15; a cancel ends it), the cancel, and the classification of what fails into the
``error`` of the entry (`grun.worker.Worker._error_for`: a `GrunError` keeps its code and params, `EngineTimeout` is
``engine.timeout``, an `EngineError` with a ``code`` keeps it, any other is ``engine.failed``, anything else
``worker.unexpected``).

What stays here is the adapter, `VoiceRunner`, which is grun's engine (``run``) and order store
(``attempt_for_entry``, ``add_attempt``, invariant 9) at once, and `_WorkerQueue`, the queue the worker uses:

* ``voice``: the design model of the machine profile -> engine ``design`` (instruction of the entry, test text, seed).
* ``line``: the voice print of the reference take the entry was made with, for the production model
  (`queue.production_model`; ``worker.print_missing`` with its model, voice and take if the files are not there,
  ``worker.print_other_model`` if the take is an imported print of another model; a print take needs only its
  ``.spk``; ``worker.print_lost`` if that file is gone) -> engine ``line``, with ``said`` instead of the text when the line has one and, with ``split``, one call
  per sentence (`wavjoin`).
* ``prints``: for each model `orders.missing_prints` says the take lacks: engine ``voiceprint`` on the take's audio ->
  ``orders.set_prints``. A model that fails stops the job (the ones already made stay); so does a take whose text was
  corrected meanwhile (``order.print_text_changed``: that print is deleted).
* ``check``: the take filter (`verifier.check`) on one take; the verdict goes to its ``check``. A discarded take is
  left without one; with ``check: off`` in the machine profile the verdict is ``off``; neither runs anything nor takes
  the machine lock. A filter that fails (`verifier.VerifierError`, ``engine.low_memory``, no audio) stores the verdict
  ``error`` with its reason and fails the entry; a cancel kills the filter and stores nothing.

After each ``voice`` or ``line`` take the worker queues its ``check`` (`queue.enqueue_check`); with ``check: off`` the
take is stored with the verdict ``off`` and there is no job.

A take runs with the effective sampling it was queued with (``sampling`` of the entry, completed with
`sampling.effective`: an entry from before 0.4.1 has none) and also stores ``sha256`` of its audio and ``checks``
(`checks.for_take`: metrics and warnings without listening, or ``{"error": code}``; never fails the job). `build_job`
builds the engine job and `run_job` runs it (also used by `replay`, with `_wait_for_memory` and `_error_for`).

Audio: named after the queue entry id. The engine writes ``attempts/q<entry>/.pending.wav``; `VoiceRunner.add_attempt`
`os.replace`s it onto ``audio.wav`` and only then calls `orders.add_attempt(..., entry_id=entry)`, idempotent per
entry: a crash at any point leaves either no attempt or one with its audio, and a retry never duplicates it (a take
already stored is found by ``attempt_for_entry`` and never made twice). The pending file is removed on every failure
or cancel (`VoiceRunner.run` and `_WorkerQueue.finish`; after a kill, `queue.clean_pending` at the next recovery);
if `add_attempt` fails the moved audio is removed too. On start the worker also deletes the ``.qwentts-*`` folders a
killed run left (`clean_workdirs`, holding the machine lock; skipped if another holds it).

Memory (D15, F2.3): only an engine that watches memory (`Engine.watches_memory`, the real one) makes the job wait for
``minFreeMemoryMb`` (`VoiceRunner.min_free_memory_mb`); the fake one never waits. During the run the engine's watchdog
aborts below ``watchMemoryMb`` (``engine.low_memory``).

Log (D16, `log`): one line for every operation that fails or succeeds (a ``prints`` job writes one per model); a
cancel writes none, and neither does a ``check``. It is written by `_WorkerQueue.finish` just before the entry is closed (best effort: it never
fails the entry; ``worker.log_failed`` on stderr) and, for ``prints``, per model by the runner. The entry ``error`` is
the one grun makes, plus ``"errors"`` (schema errors) when a `GvoiceError` carries them (`_for_grun`)."""
from __future__ import annotations

import contextlib
import dataclasses
import functools
import os
import shutil
import sys
import time
from pathlib import Path

from grun import i18n as grun_i18n
from grun import queue as grun_queue
from grun import worker as grun_worker
from grun.errors import GrunError

from . import engine as engine_mod
from . import (checks, errors, i18n, limits, log, machine_lock, orders, paths, queue, sampling, speech_locale,
               verifier, wavjoin)
from .errors import GvoiceError

MEMORY_POLL_S = 0.5  # how often a job waiting for memory looks again


def lock_path():
    return queue.worker_lock_path()


def _unlink(path) -> None:
    with contextlib.suppress(OSError):
        os.unlink(path)


def _as_grun(exc: BaseException) -> BaseException:
    """A `GvoiceError` that carries schema errors as a `GrunError` whose ``errors`` param the worker stores in the entry
    (`grun.worker.Worker._error_for`); any other error as it is."""
    if isinstance(exc, GvoiceError) and exc.errors:
        return GrunError(exc.code, errors=exc.errors, **exc.params)
    return exc


def _for_grun(fn):
    """Make what `fn` raises what grun classifies (`_as_grun`)."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except GvoiceError as exc:
            converted = _as_grun(exc)
            if converted is exc:
                raise
            raise converted from exc
    return wrapper


_OPERATION = {"voice": log.OP_DESIGN, "line": log.OP_LINE, "prints": log.OP_PRINT}


def _log_line(entry: dict, machine: dict, provider: str, result=None, error=None, stats=None, **spec) -> None:
    """Append the D16 line of one operation (the `spec` fields: ``model``, ``text``...); never raises."""
    try:
        spec.setdefault("seed", entry.get("seed"))
        spec.setdefault("text", entry.get("text"))
        record = log.record_for(entry["key"], entry["kind"], spec, machine, provider, result=result, error=error,
                                operation=_OPERATION[entry["kind"]], stats=stats)
        log.append(entry["project"], record)
    except Exception:  # the log must never hide the real failure
        pass


def clean_workdirs() -> int:
    """Delete the ``.qwentts-*`` and ``.replay-*`` (inside a take's folder) folders under the projects' data that a
    killed run left, and an ``attempts/q<entry>`` folder that this leaves empty; returns how many workdirs. Only safe
    with the worker lock and the machine lock held (no engine nor replay is alive)."""
    from . import engine_qwentts, replay
    prefixes = (engine_qwentts.WORKDIR_PREFIX, replay.REPLAY_PREFIX)
    removed = 0
    for root, dirs, _files in os.walk(paths.data_dir() / "projects"):
        before = removed
        for name in list(dirs):
            if name.startswith(prefixes):
                shutil.rmtree(os.path.join(root, name), ignore_errors=True)
                dirs.remove(name)
                removed += 1
        if removed > before and orders.QUEUE_FOLDER.fullmatch(os.path.basename(root)) \
                and os.path.basename(os.path.dirname(root)) == "attempts":
            with contextlib.suppress(OSError):
                os.rmdir(root)  # only if it is empty
    return removed


def _model_of(machine: dict, use: str):
    """The model the profile names for `use` (``design``), checked against the profile."""
    model = (machine.get("models") or {}).get(use)
    if model is not None:
        limits.check_model(use, model, machine)
    return model


def _split_line(pieces: list, job, eng, should_cancel):
    """Speak each of `pieces` (one engine call each, `job` with that text), join them with `wavjoin.GAP_MS` of silence
    into ``job.output`` and return the last result with the summed times and the length of the joined audio. The parts
    are removed."""
    output = Path(job.output)
    parts, results = [], []
    try:
        for index, piece in enumerate(pieces):
            part = output.parent / (orders.PART_NAME % index)
            parts.append(part)
            results.append(eng.line(dataclasses.replace(job, text=piece, output=str(part)), should_cancel))
        audio_ms = wavjoin.join(parts, output)
    finally:
        for part in parts:
            _unlink(part)
    known = [r.load_ms for r in results if r.load_ms is not None]
    return dataclasses.replace(
        results[-1], duration_ms=sum(r.duration_ms for r in results), audio_ms=audio_ms,
        load_ms=sum(known) if known else None)  # 0 is a time; None only when no part measured it


def build_job(project: str, p: dict, output, machine: dict, model, device=None, no_fallback=False):
    """The engine job of a take and the spec fields it adds: ``(job, extra)``. The one place a ``voice`` or ``line``
    job is built, for the worker (`_take`) and for `replay`. `p` has ``kind``, ``seed``, ``text``, ``sampling`` and,
    for a voice, ``instruction`` and ``locale``; for a line, ``voice`` and ``reference`` (the take id in that voice:
    its text is the one used, and its locale unless `p` has ``locale``, which `replay` takes from the line's take;
    with ``readAsSpanish``, only for a gl-ES one, the engine reads in Spanish and the take stays gl-ES;
    ``worker.print_missing`` if its prints for `model` are not there)."""
    common = dict(seed=p["seed"], text=p["text"], output=str(output), model=model, device=device, machine=machine,
                  timeout_s=limits.timeout_s(machine), sampling=p["sampling"], no_fallback=no_fallback)
    if p["kind"] == "voice":
        job = engine_mod.DesignJob(instruction=p["instruction"], language=speech_locale.language(p.get("locale")),
                                   **common)
        extra = {"instruction": p["instruction"]}
        if p.get("locale"):
            extra["locale"] = p["locale"]
        return job, extra
    voice = p["voice"]
    voice_order = orders.get(project, voice)
    reference = next((a for a in voice_order["attempts"] if a["id"] == p["reference"]), None)
    if reference is None:
        raise GvoiceError("order.reference_unknown", reference=str(p["reference"]), voice=voice)
    spk, rvq = orders.print_paths(project, voice, reference, model)
    print_only = reference.get("origin") == "print"  # no codes and no reference text: --ref-spk alone
    if print_only and model not in reference["prints"]:  # an imported print: no job can make another model's
        raise GvoiceError("worker.print_other_model", model=model, voice=voice, take=reference["id"],
                          printed=", ".join(reference["prints"]))
    if print_only and not spk.is_file():  # nothing to make it from again: only importing the file restores it
        raise GvoiceError("worker.print_lost", model=model, voice=voice, take=reference["id"])
    if not (spk.is_file() and (print_only or rvq.is_file())):
        raise GvoiceError("worker.print_missing", model=model, voice=voice, take=reference["id"])
    locale = p["locale"] if "locale" in p else reference.get("locale")  # the take's, not the voice's now
    spoken = locale  # whose engine language is used; the take keeps `locale`
    if p.get("readAsSpanish"):
        if locale != speech_locale.GALICIAN:  # the voice may have been chosen again since the order was submitted
            raise GvoiceError("order.read_as_spanish_not_gl", voice=voice, locale=locale or "-")
        spoken = "es-ES"
    said = p.get("said") or p["text"]  # what the engine is given; the take keeps the text
    pieces = wavjoin.split_sentences(said) if p.get("split") else [said]
    common["text"] = pieces[0] if len(pieces) == 1 else said
    job = engine_mod.LineJob(
        spk=str(spk), rvq=None if print_only else str(rvq), reference_text=reference.get("text"),
        language=speech_locale.language(spoken),
        **common)
    extra = {"voice": voice, "reference": p["reference"],
             "referenceRevision": reference.get("revision", 0)}  # of the text read for this job
    if locale:
        extra["locale"] = locale
    if p.get("said"):
        extra["said"] = p["said"]
    if p.get("readAsSpanish"):
        extra["readAsSpanish"] = True
    if len(pieces) > 1:
        extra["split"] = True
    return job, extra


def run_job(eng, job, should_cancel, split=False):
    """Run a job built by `build_job` on the engine; with `split` (the ``split`` of its spec fields) a line is spoken
    sentence by sentence."""
    if isinstance(job, engine_mod.DesignJob):
        return eng.design(job, should_cancel)
    if split:
        return _split_line(wavjoin.split_sentences(job.text), job, eng, should_cancel)
    return eng.line(job, should_cancel)


def _wait_for_memory(entry: dict, eng, machine: dict, should_cancel, lang=None, say=None) -> None:
    """Wait (polling, cancelable) until free memory is at least ``minFreeMemoryMb``, outside the worker (`replay`; the
    worker's own wait is grun's, `VoiceRunner.min_free_memory_mb`). Engines that do not watch memory (the fake one) never
    wait. Says why it waits, once, on stderr: with grun's text of the entry, or with ``say(free, min)`` (`bench`)."""
    if not getattr(eng, "watches_memory", False):
        return
    said = False
    while True:
        free = limits.available_memory_mb()
        try:
            limits.check_memory(free, machine)
            return
        except limits.LimitError as exc:
            if not said:
                said = True
                if say is not None:
                    text = say(exc.params["free"], exc.params["min"])
                else:  # grun's text, the one of the worker's own wait
                    text = grun_i18n.t("worker.waiting_memory", lang, id=entry["id"], free=exc.params["free"],
                                       min=exc.params["min"])
                print(text, file=sys.stderr)
        if should_cancel():
            raise machine_lock.WaitCancelled()
        time.sleep(MEMORY_POLL_S)


class VoiceRunner:
    """grun's engine and order store for gvoice (see the module docstring). One per `run`; it keeps what the entry in
    progress needs for its log line (``ctx``: spec, result, stats), that `_WorkerQueue.finish` reads."""

    def __init__(self, engine: engine_mod.Engine, lang=None):
        self.engine = engine
        self.lang = lang
        self.machine = {}
        self.ctx = None

    # -- the profile ---------------------------------------------------------------------------------------

    @_for_grun
    def load_profile(self) -> dict:
        """The machine profile as it is when the entry is claimed: after `enqueue`, but before the wait for the machine
        lock, so an edit made during that wait does not reach this take (the next entry reads it)."""
        self.ctx = None
        self.machine = {}
        self.machine = limits.load_machine()
        return self.machine

    def min_free_memory_mb(self, job):
        """What the worker waits for before the run: ``minFreeMemoryMb`` with an engine that watches memory, else 0."""
        if not getattr(self.engine, "watches_memory", False):
            return 0
        return job.machine.get("minFreeMemoryMb") or 0

    # -- the order store (invariant 9) -------------------------------------------------------------------------

    @_for_grun
    def attempt_for_entry(self, entry: dict):
        """Start of the entry: its order must exist; the id of the take it already made (a crash after `add_attempt`),
        else ``None``. A ``prints`` job has none: its finished models are skipped by `orders.missing_prints`."""
        self.ctx = {"id": entry["id"], "spec": {}, "result": None, "take": None, "tmp": None, "stats": None}
        if entry.get("kind") not in queue.KINDS:  # grun checks the state of an entry, not the kinds of the app
            raise GvoiceError("queue.corrupt", path=str(queue.queue_path()))
        project, key = entry["project"], entry["key"]
        orders.get(project, key)
        if entry["kind"] == "check":
            return self._check_settled(entry)
        if entry["kind"] == "prints":
            return None
        existing = orders.attempt_for_entry(project, key, entry["id"])
        return None if existing is None else existing["id"]

    @_for_grun
    def add_attempt(self, entry: dict, result):
        """The result exists: store the take (``voice``, ``line``) and return its id; for ``prints`` and ``check``,
        the take."""
        if entry["kind"] in ("prints", "check"):
            return entry["take"]
        tmp = self.ctx["tmp"]
        final = tmp.parent / "audio.wav"
        try:
            os.replace(tmp, final)
        except OSError as exc:
            raise GvoiceError("worker.audio_move", reason=str(exc))
        take = dict(self.ctx["take"])
        if self.machine.get("check") == "off":
            take["check"] = orders.check_record("off")
        try:  # the take is recorded whatever the analysis says (a bad WAV is ``checks: {"error": ...}``)
            take.update(checks.for_take(entry["project"], final, take.get("said") or entry["text"]))  # what was spoken
        except Exception:
            take["checks"] = {"error": "take.analysis_failed"}
            with contextlib.suppress(OSError):  # the analysis failing must not cost `replay` its expected hash
                take["sha256"] = checks.sha256_of(final)
        try:
            return orders.add_attempt(entry["project"], entry["key"], take, entry_id=entry["id"])
        except BaseException:  # nothing refers to the audio
            _unlink(final)
            raise

    # -- the engine ----------------------------------------------------------------------------------------------

    @_for_grun
    def run(self, job, on_progress, should_cancel, pass_fds):
        """The job of the entry; the engine itself keeps the machine lock open in its child (`machine_lock.held_fds`)."""
        entry, machine, ctx = job.entry, job.machine, self.ctx
        try:
            if entry["kind"] == "prints":
                return self._prints(entry, machine, should_cancel)
            if entry["kind"] == "check":
                return self._check(entry, machine, should_cancel)
            return self._take(entry, machine, should_cancel)
        except BaseException as exc:
            ctx["stats"] = getattr(exc, "stats", None)
            if ctx["tmp"] is not None:  # nothing was moved yet: the pending audio goes
                _unlink(ctx["tmp"])
                with contextlib.suppress(OSError):
                    ctx["tmp"].parent.rmdir()
            raise

    def _take(self, entry: dict, machine: dict, should_cancel):
        """A ``voice`` or ``line`` take up to the pending audio; returns the engine's result."""
        ctx = self.ctx
        project, key = entry["project"], entry["key"]
        tmp = orders.pending_audio_path(project, key, entry["id"])
        ctx["tmp"] = tmp
        tmp.parent.mkdir(parents=True, exist_ok=True)
        # the effective sampling the entry was queued with (an entry from before 0.4.1 has none, a partial one is
        # completed: resolved now)
        take_sampling = sampling.merge(entry.get("sampling"), sampling.effective(project, orders.get(project, key)))
        spec = {"seed": entry["seed"], "text": entry["text"], "sampling": take_sampling}
        params = {"kind": entry["kind"], "seed": entry["seed"], "text": entry["text"], "sampling": take_sampling}
        if entry["kind"] == "voice":
            model = _model_of(machine, "design")
            params.update(instruction=entry["instruction"], locale=entry.get("locale"))
        else:
            model = queue.production_model(project, machine)
            limits.check_model("produce", model, machine)
            params.update(voice=entry.get("voice") or orders.get(project, key)["voice"],  # old queue files have no voice
                          reference=entry["reference"], said=entry.get("said"), split=entry.get("split"),
                          readAsSpanish=entry.get("readAsSpanish"))
        job, extra = build_job(project, params, tmp, machine, model)
        spec.update(extra)
        ctx["spec"] = {"model": model, "text": entry["text"]}
        result = run_job(self.engine, job, should_cancel, extra.get("split", False))
        ctx["result"] = result
        ctx["take"] = dict(spec, result=result)
        return result

    def _prints(self, entry: dict, machine: dict, should_cancel):
        """The ``prints`` job: one voice print per missing model. Returns the take id."""
        project, key, take = entry["project"], entry["key"], entry["take"]
        order = orders.get(project, key)
        attempt = next((a for a in order["attempts"] if a["id"] == take), None)
        if attempt is None:
            raise GvoiceError("order.attempt_unknown", attempt=take, order=key)
        audio = orders.attempt_audio(project, key, attempt)
        if "audioMs" not in attempt or not audio.is_file():
            raise GvoiceError("worker.take_without_audio", take=take, voice=key)
        provider = self.engine.provider
        for model in orders.missing_prints(project, key, take):
            spk, rvq = orders.print_paths(project, key, attempt, model)
            job = engine_mod.PrintJob(
                reference=str(audio), text=attempt["text"], model=model, spk=str(spk), rvq=str(rvq),
                machine=machine, timeout_s=limits.timeout_s(machine))
            try:
                result = self.engine.voiceprint(job, should_cancel)
            except engine_mod.Cancelled:
                raise
            except Exception as exc:
                _log_line(entry, machine, provider, error=queue.error_text(_error_of(exc), "en"),
                          stats=getattr(exc, "stats", None), model=model, text=attempt["text"])
                raise
            try:
                orders.set_prints(project, key, take, model, result, text=attempt["text"])
            except Exception as exc:
                _log_line(entry, machine, provider, error=queue.error_text(_error_of(exc), "en"), model=model,
                          text=attempt["text"])
                raise
            _log_line(entry, machine, provider, result=result, model=model, text=attempt["text"])
        return take

    # -- the take filter -------------------------------------------------------------------------------------------

    def _checked_take(self, entry: dict) -> dict:
        order = orders.get(entry["project"], entry["key"])
        attempt = next((a for a in order["attempts"] if a["id"] == entry["take"]), None)
        if attempt is None:
            raise GvoiceError("order.attempt_unknown", attempt=entry["take"], order=entry["key"])
        return attempt

    def _check_settled(self, entry: dict):
        """The take id when its ``check`` job has nothing to run (so it needs no machine lock), else ``None``: the
        take was discarded (it stays unchecked), this very entry already stored its verdict (its worker died before
        closing it) or the profile has the filter off (verdict ``off``)."""
        attempt = self._checked_take(entry)
        if attempt["state"] == "discarded" or _judged_by(attempt, entry):
            return entry["take"]
        if self.machine.get("check") != "off":
            return None
        if "check" not in attempt:
            orders.set_check(entry["project"], entry["key"], entry["take"], orders.check_record("off"))
        return entry["take"]

    def _check(self, entry: dict, machine: dict, should_cancel) -> None:
        """The ``check`` job: the filter on one take (a batch of one); its verdict goes to the take."""
        project, key, take = entry["project"], entry["key"], entry["take"]
        attempt = self._checked_take(entry)
        try:
            audio = orders.attempt_audio(project, key, attempt)
            if not audio.is_file():
                raise GvoiceError("worker.take_without_audio", take=take, voice=key)
            watch = None
            if getattr(self.engine, "watches_memory", False):
                from .engine_qwentts import MemoryWatch
                watch = MemoryWatch(machine)
            # a take without locale (a voice that names none) goes as ``und``: the filter says it cannot judge it
            item = {"id": str(take), "audio": os.path.abspath(audio), "text": attempt["text"],
                    "locale": attempt.get("locale") or "und"}
            found = verifier.check([item], should_cancel=should_cancel, on_tick=watch)[str(take)]
        except engine_mod.Cancelled:
            raise
        except (GvoiceError, engine_mod.EngineError) as exc:
            error = _error_of(exc)
            reason = {"code": error["code"], "detail": queue.error_text(error, "en")}
            orders.set_check(project, key, take, dict(orders.check_record("error", [reason]), **_stamp(entry)))
            raise
        record = orders.check_record(
            found["verdict"], found["reasons"], found["warnings"], found["metrics"], found["verifier"])
        orders.set_check(project, key, take, dict(record, **_stamp(entry)))

    def _queue_check(self, entry: dict, take) -> None:
        """After a ``voice`` or ``line`` take. If it cannot be queued the take stays unchecked, and it says so."""
        try:
            queue.enqueue_check(entry["project"], entry["key"], take)
        except Exception as exc:
            print(i18n.t("worker.check_not_queued", self.lang, id=entry["id"], reason=exc), file=sys.stderr)

    # -- the log ---------------------------------------------------------------------------------------------------

    def closing(self, q, entry_id, state: str, error, take=None) -> None:
        """Called by `_WorkerQueue.finish` before the entry is closed: the pending audio of a failed or cancelled
        entry goes, a done ``voice`` or ``line`` queues the ``check`` of its `take` (before the entry is closed: a
        worker that dies in between runs the entry again and queues it then), and its D16 line is written (``failed``
        or ``done``; ``prints`` wrote its own, ``check`` has none). Never raises."""
        try:
            entry = q.get(entry_id)
        except Exception:
            return
        if state != "done":
            with contextlib.suppress(Exception):
                queue.clean_pending(entry)
        if state == "done" and entry["kind"] in ("voice", "line") and take is not None:
            self._queue_check(entry, take)
        if entry["kind"] in ("prints", "check") or state == "cancelled":
            return
        ctx = self.ctx if self.ctx and self.ctx["id"] == entry_id else {"spec": {}, "result": None, "stats": None}
        provider = self.engine.provider
        if state == "failed":
            _log_line(entry, self.machine, provider, error=queue.error_text(error, "en") or (error or {}).get("code"),
                      stats=ctx["stats"], **ctx["spec"])
        elif ctx["result"] is not None:  # a take found already stored has no result: nothing to log
            try:
                log.append(entry["project"], log.record_for(
                    entry["key"], entry["kind"], dict(entry, **ctx["spec"]), self.machine, provider,
                    result=ctx["result"], operation=_OPERATION[entry["kind"]]))
            except Exception as exc:
                print(i18n.t("worker.log_failed", self.lang, id=entry_id, reason=exc), file=sys.stderr)


def _stamp(entry: dict) -> dict:
    """Which ``check`` entry wrote a verdict: a later one (``gvoice check``) judges the take again."""
    return {"queueEntry": entry["id"], "enqueuedAt": entry.get("enqueuedAt")}


def _judged_by(attempt: dict, entry: dict) -> bool:
    check = attempt.get("check") or {}
    return {name: check.get(name) for name in ("queueEntry", "enqueuedAt")} == _stamp(entry)


_CLASSIFIER = grun_worker.Worker(None, None, app="gvoice", load_profile=None)


def _error_of(exc: BaseException) -> dict:
    """The ``error`` of an entry for `exc`, as the worker stores it (for the log line of a failed print and for the
    error of ``gvoice take replay``)."""
    return _CLASSIFIER._error_for(_as_grun(exc))


_error_for = _error_of  # the name `cli` uses for ``take replay``


class _WorkerQueue(grun_queue.Queue):
    """The queue of the worker: its recovery also deletes the workdirs of a killed engine, and closing an entry writes
    its D16 log line (`VoiceRunner.closing`)."""

    runner = None

    def recover_orphans(self) -> dict:
        recovered = super().recover_orphans()  # grun's worker reports each one (``OrphanRecovered``)
        # held while cleaning, without waiting: an engine orphaned by a killed worker still has it (and its folder),
        # and a `replay` cannot create its folder meanwhile
        with contextlib.suppress(machine_lock.WaitCancelled, GvoiceError):
            with machine_lock.hold(lambda: True):
                clean_workdirs()
        return recovered

    def finish(self, entry_id, state, error=None, attempt_id=None):
        if self.runner is not None:
            self.runner.closing(self, entry_id, state, error, attempt_id)
        return super().finish(entry_id, state, error=error, attempt_id=attempt_id)


def run(once: bool = False, engine=None, lang=None) -> int:
    """Process queued entries (one with `once`, else until none is left); returns how many were handled.

    `lang` is the language of the messages the worker prints. Raises ``GvoiceError("worker.already_running")`` if
    another process holds the worker lock and ``GvoiceError("worker.lock_failed")`` (runtime 0.6, grun 0.1.0) if the lock cannot be
    opened or taken."""
    runner = VoiceRunner(engine or engine_mod.get_engine(), lang)
    work_queue = queue._queue(_WorkerQueue)
    work_queue.runner = runner
    worker = grun_worker.Worker(work_queue, runner, app="gvoice", load_profile=runner.load_profile, order_store=runner,
                                lang=lang, memory_poll_s=MEMORY_POLL_S)
    try:
        work_queue.list_entries()  # grun's `Worker.run` swallows a failing queue (`queue.corrupt`): fail here instead
        return worker.run(once)
    except GrunError as exc:
        raise errors.from_grun(exc) from None
