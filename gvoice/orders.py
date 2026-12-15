"""Orders and takes (D10): storage, states, notes, choose and undo, voice prints and stale lines.

Copiado de gimg@fa1076e (D7); adaptado a gvoice (D9, D10): sin perfiles, composición, texto, plantillas, borradores
ni entrega; el pedido se identifica por proyecto + clave, y hay dos tipos, `voice` y `line`.

Layout: ``<data>/projects/<project>/orders/<key>/@/order.json``. The ``@`` folder keeps key ``a/b`` apart from
key ``a`` (a key segment cannot hold ``@``). Beside ``order.json``, one folder per attempt (a *take*):
``@/attempts/<id>/`` (or ``q<entry>`` for an attempt made by a queue entry) with ``audio.wav`` and, for a voice,
``prints/<model>.spk`` and ``prints/<model>.rvq`` (the voice prints, one pair per base model of the project's
``printModels``).

* ``voice``: each attempt is a take with a seed, the test text and the instruction built from the design sheet
  (`sheet.instruction`). Choosing a take makes it the voice's *reference* (it fixes the voice); `submit` also returns
  the `sheet.warnings` (never stored, never blocking).
  A voice is *designed* (takes with ``origin: "design"``) or *cloned*: its order holds ``clip`` (``audio``, ``text``,
  ``source``) instead of a sheet, and its takes are clips of a human voice (``origin: "clip"``, ``sourceSha256``,
  ``seed: None``, no ``instruction``; take 1 is the clip). A voice never changes class (``order.clip_kind_changed``).
  A third class is the *print-only* voice: its order holds ``print`` (``spk``, ``model``, ``source``) and its one take
  (``origin: "print"``, ``sourceSha256``, no audio, no ``audioMs``, ``prints[model]`` with ``spkOnly``) is chosen on
  import; the lines of such a voice are made with ``--ref-spk`` alone (no ``.rvq`` or reference text).
  An attempt without ``origin`` (older data) is a ``design`` one; read it with ``attempt.get("origin", "design")``.
* ``voice`` from a sample (0.3.0): instead of a design sheet the order carries ``sample`` (``audio``, ``text``,
  ``source``, ``license``) and a required ``locale``; it has no test text and no seed. `submit` validates the WAV,
  copies it to ``attempts/<id>/audio.wav`` and records one take with ``source: "sample"``, the transcript as
  ``text``, the ``locale``, ``audioMs``, ``seed: null``, ``sha256`` of the audio and no ``instruction``; the order
  keeps ``sample`` as ``{source, license, text, sha256}`` (never the original path). The same audio (same sha256)
  again adds no take; another one adds a take. Choosing a take fixes the voice as for any voice; such a voice makes
  no design takes (`attempt_specs`: ``order.sample_no_takes``) and an order never changes between design sheet and
  sample (``order.origin_changed``).
* ``line``: a voice (a ``voice`` order of the same project with a chosen reference) and a text. Each attempt records
  the voice (``voice``) and the reference take (``reference``) it was made with. A chosen line is *stale*
  (`is_stale`) when its voice changed or that take is not the voice's current reference; it is computed, never stored, and nothing regenerates it by itself.

This module neither enqueues nor runs the engine (queue and worker, F1.5): `add_attempt` and `set_prints` are what
the worker calls with an `EngineResult`. `choose` and `undo` return the old and new chosen ids.

Both go through the take filter (`filter_block`): a generated take (one with ``queueEntry``; clip, print and sample
takes are not) is elected only with the verdict ``pass`` or ``off``, unless the machine profile has ``check: off``.
``choose(..., force=True)`` elects it anyway and records ``forced: true`` and ``forcedReason`` on the take.
Every read-modify-write holds `fsutil.lock` of ``order.json``. All raise `GvoiceError` with codes ``order.*``.

Public API: `submit`, `is_sample`, `attempt_specs`, `add_attempt`, `attempt_for_entry`, `attempt_dir`, `attempt_audio`,
`pending_audio_path`, `print_paths`, `missing_prints`, `set_prints`, `check_record`, `set_check`, `filter_block`, `take_gate`, `mark`, `note`, `choose`, `undo`, `reference`,
`is_stale`, `stale_lines`, `get`, `detail`, `list_orders`."""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import os
import random
import re
import tempfile
import wave
from datetime import datetime, timezone
from pathlib import Path

from grun import fsutil

from . import checks, limits, listening, paths, projects, sampling, schema, sheet, speech_locale
from .errors import GvoiceError

STATES = ("new", "candidate", "discarded")
SEED_LIMIT = schema.load_schema("common")["$defs"]["seed"]["maximum"] + 1  # one place: common.schema.json
TYPES = ("voice", "line")
CLIP_MIN_SECONDS = 3
CLIP_MAX_SECONDS = 30
ORIGINS = ("design", "clip", "print")
SAMPLE_MAX_MB = 64
_ORDER_FILE = "order.json"
_MARK = "@"
_rng = random.SystemRandom()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _check_fields_of(probe: dict) -> None:
    errors = schema.validate(probe, schema.load_schema("order"))
    if errors:
        raise GvoiceError("order.invalid", errors=errors)


def _check_key(key) -> None:
    """`key` must satisfy the order schema (``key`` pattern) and D25."""
    _check_fields_of({"key": key, "type": "line", "voice": "x", "text": "x"})
    paths.check_key(key)


def _order_dir(project: str, key: str) -> Path:
    """Folder of one order. Every public entry point builds it, so the key is validated here."""
    _check_key(key)
    return paths.inside(paths.project_data_dir(project), "orders/%s/%s" % (key, _MARK))


def _order_file(project: str, key: str) -> Path:
    return _order_dir(project, key) / _ORDER_FILE


def _read(project: str, key: str) -> dict:
    path = _order_file(project, key)
    try:
        data = fsutil.read_json(path)
    except FileNotFoundError:
        raise GvoiceError("order.unknown", project=project, order=key)
    except (OSError, ValueError):
        raise GvoiceError("order.corrupt", path=str(path))
    return _shape(data, path)


def _shape(data, path) -> dict:
    if (not isinstance(data, dict) or not isinstance(data.get("attempts"), list)
            or data.get("type") not in TYPES or not isinstance(data.get("key"), str)
            or "chosen" not in data or not isinstance(data.get("chosenHistory"), list)):
        raise GvoiceError("order.corrupt", path=str(path))
    return data


def _modify(project: str, key: str, change):
    """Locked read-modify-write: `change(order)` edits in place and returns the call's result."""
    path = _order_file(project, key)
    if not path.exists():  # do not create folders or lock files for an unknown order
        raise GvoiceError("order.unknown", project=project, order=key)
    with fsutil.lock(path):
        order = _read(project, key)
        result = change(order)
        order["updatedAt"] = _now()
        fsutil.write_json(path, order)
    return result


def _attempt(order: dict, attempt_id) -> dict:
    for item in order["attempts"]:
        if type(attempt_id) is int and item["id"] == attempt_id:
            return item
    raise GvoiceError("order.attempt_unknown", attempt=attempt_id, order=order["key"])


def _is_type(order: dict, expected: str) -> None:
    if order["type"] != expected:
        raise GvoiceError("order.wrong_type", order=order["key"], type=order["type"], expected=expected)


def _voice_order(project: str, voice: str) -> dict:
    """The ``voice`` order `voice` of the project, or ``order.voice_unknown``."""
    try:
        record = _read(project, voice)
    except GvoiceError as exc:
        if exc.code != "order.unknown":
            raise
        record = None
    if record is None or record["type"] != "voice":
        raise GvoiceError("order.voice_unknown", project=project, voice=voice)
    return record


def _fixed_voice(project: str, voice: str) -> tuple:
    """``(voice order, its reference attempt id)``; ``order.voice_not_fixed`` if no take is chosen yet."""
    record = _voice_order(project, voice)
    if record["chosen"] is None:
        raise GvoiceError("order.voice_not_fixed", voice=voice)
    return record, record["chosen"]


def _read_clip(project: str, clip: dict) -> tuple:
    """``(wav bytes, sha256 hex, duration ms)`` of ``clip["audio"]``, a path relative to the project root (D25).
    Raises ``order.clip_missing``, ``order.clip_not_wav`` or ``order.clip_duration``."""
    root = projects.get(project)["root"]
    path = paths.inside(root, clip["audio"])
    if not path.is_file():
        raise GvoiceError("order.clip_missing", path=clip["audio"])
    try:
        data = path.read_bytes()
    except OSError:
        raise GvoiceError("order.clip_missing", path=clip["audio"])
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            frames, rate = w.getnframes(), w.getframerate()
            w.readframes(min(frames, 1))
    except (wave.Error, EOFError, ValueError, OSError):
        raise GvoiceError("order.clip_not_wav", path=clip["audio"])
    if rate <= 0:
        raise GvoiceError("order.clip_not_wav", path=clip["audio"])
    seconds = frames / rate
    if not CLIP_MIN_SECONDS <= seconds <= CLIP_MAX_SECONDS:
        raise GvoiceError("order.clip_duration", path=clip["audio"], seconds="%.1f" % seconds,
                          min=CLIP_MIN_SECONDS, max=CLIP_MAX_SECONDS)
    return data, hashlib.sha256(data).hexdigest(), int(round(seconds * 1000))


def _read_print(project: str, print_: dict) -> tuple:
    """``(spk bytes, sha256 hex)`` of ``print_["spk"]``, a path relative to the project root (D25).
    Raises ``order.print_missing`` (no such file or empty)."""
    root = projects.get(project)["root"]
    path = paths.inside(root, print_["spk"])
    try:
        data = path.read_bytes()
    except OSError:
        data = b""
    if not data:
        raise GvoiceError("order.print_file_missing", path=print_["spk"])
    return data, hashlib.sha256(data).hexdigest()


def _voice_class(record: dict) -> set:
    """The classes (``design``, ``clip``, ``print``, ``sample``) a stored voice order shows."""
    if is_sample(record):  # its takes have ``source: "sample"`` and no ``origin``
        return {"sample"}
    found = set()
    for name in ("clip", "print"):
        if name in record:
            found.add(name)
    for a in record["attempts"]:
        found.add(a.get("origin", "design"))
    if "designSheet" in record:
        found.add("design")
    return found


def _drop_prints(order_dir: Path, take: dict) -> None:
    """Forget the voice prints of `take` and delete their files (`missing_prints` looks at the files)."""
    for model in schema.load_schema("common")["$defs"]["baseModel"]["enum"]:
        for ext in ("spk", "rvq"):
            paths.inside(order_dir, "%s/prints/%s.%s" % (take["dir"], model, ext)).unlink(missing_ok=True)
    take["prints"] = {}


def clip_relative(project: str, source) -> str:
    """The path of a clip file of the system (relative to the cwd, or absolute) as a POSIX path relative to the root
    of the project, links resolved. Outside the root: ``order.clip_outside``."""
    root = Path(projects.get(project)["root"]).resolve()
    try:
        target = Path(source).expanduser().resolve()
        return target.relative_to(root).as_posix()
    except (ValueError, OSError, RuntimeError):
        raise GvoiceError("order.clip_outside", path=str(source), root=str(root))


def submit(project: str, order: dict) -> dict:
    """Create or update an order; returns the stored record (a copy).

    `order` follows the ``order`` schema. A ``line`` needs a ``voice`` order of the project with a chosen reference
    (``order.voice_unknown`` / ``order.voice_not_fixed``). Resubmitting the same key replaces seed (a missing ``seed``
    clears it), testText and designSheet (voice) or voice and text (line), and keeps attempts, chosen and history;
    its type cannot change (``order.type_changed``). Does not enqueue. A voice resubmitted without ``locale`` keeps
    the one it has; a new ``locale`` replaces it. A new voice (design sheet, clip or print) needs a
    ``locale`` (``order.locale_required``): without one the take filter could not judge its takes.

    A ``voice`` carries a ``designSheet`` + ``testText`` or a ``clip`` (``{audio, text, source?}``, ``audio`` relative
    to the project root: a PCM WAV of 3 to 30 s). A clip becomes take 1 (``origin: "clip"``, the audio copied to
    ``attempts/<id>/audio.wav``, ``sourceSha256``, ``audioMs``, no seed); resubmitting a clip with the same sha256 as
    an existing clip take adds nothing, another one adds a take. With the same audio and a corrected ``text`` the take
    gets the new text and loses its voice prints (made with the old one): choosing it again makes them. A voice keeps
    its class (``order.clip_kind_changed``). Each such correction raises the take's ``revision`` (absent: 0). A
    ``print`` adds a take, chosen at once; if a take already has the same sha256 for the same base model, that one is
    chosen instead (``order.choose_discarded`` if it is discarded, and nothing is stored) and its ``.spk`` is written
    again if it was lost. Resubmitting the same clip or print with an explicit ``locale`` sets it on that take too.

    A ``voice`` also gets ``warnings``, a list of ``{"code", "params"}`` from `sheet.warnings` (D11): it is in the
    returned copy only, never stored, and does not block."""
    _check_fields_of(order)
    paths.check_key(order["key"])
    projects.get(project)
    key = order["key"]
    kind = order["type"]
    sample = None
    if kind == "line":
        _fixed_voice(project, order["voice"])
        if order.get("readAsSpanish"):
            locale = _reference_and_locale(project, order["voice"])[1]
            if locale != speech_locale.GALICIAN:
                raise GvoiceError("order.read_as_spanish_not_gl", voice=order["voice"], locale=locale or "-")
        fields = {"voice": order["voice"], "text": order["text"]}
        for name in ("say", "split", "readAsSpanish"):
            if name in order:
                fields[name] = order[name]
    elif "clip" in order:
        clip = copy.deepcopy(order["clip"])
        clip_data = _read_clip(project, clip)
        fields = {"clip": clip}
        if order.get("locale") is not None:
            fields["locale"] = order["locale"]
    elif "print" in order:
        print_ = copy.deepcopy(order["print"])
        clip_data = _read_print(project, print_)
        fields = {"print": print_}
        if order.get("locale") is not None:
            fields["locale"] = order["locale"]
    elif "sample" in order:
        sample = _read_sample(order["sample"]["audio"])
        fields = {"locale": order["locale"],
                  "sample": {"source": order["sample"]["source"], "license": order["sample"]["license"],
                             "text": order["sample"]["text"], "sha256": sample["sha256"]}}
    else:
        clip_data = None
        fields = {"testText": order["testText"], "designSheet": copy.deepcopy(order["designSheet"])}
        if order.get("locale") is not None:
            fields["locale"] = order["locale"]
    fields["seed"] = order.get("seed")
    fields["sampling"] = copy.deepcopy(order["sampling"]) if "sampling" in order else None  # None: none stored
    path = _order_file(project, key)
    with fsutil.lock(path):
        now = _now()
        try:
            record = _read(project, key)
        except GvoiceError as exc:
            if exc.code != "order.unknown":
                raise
            if kind == "voice" and "locale" not in fields:  # only a new one: stored voices without it go on
                raise GvoiceError("order.locale_required", order=key, locales=", ".join(speech_locale.LOCALES))
            record = {"key": key, "type": kind, "createdAt": now, "attempts": [], "chosen": None,
                      "chosenHistory": []}
        if record["type"] != kind:
            raise GvoiceError("order.type_changed", order=key, type=record["type"], new=kind)
        if kind == "voice":
            new_class = ("sample" if sample is not None else "clip" if "clip" in fields
                         else "print" if "print" in fields else "design")
            before = _voice_class(record)
            if before and before != {new_class}:
                if before | {new_class} == {"sample", "design"}:
                    was, new = ("sample", "sheet") if new_class == "design" else ("sheet", "sample")
                    raise GvoiceError("order.origin_changed", order=key, was=was, new=new)
                raise GvoiceError("order.clip_kind_changed", order=key, type=" + ".join(sorted(before)))
            for gone in ("clip", "print", "designSheet", "testText"):
                if gone not in fields:
                    record.pop(gone, None)
        if sample is not None:
            _check_sample_unchanged(key, record, sample, order["sample"]["text"], order["locale"])
        if kind == "line":  # a resubmit replaces say, split and readAsSpanish: a missing one is cleared
            for gone in ("say", "split", "readAsSpanish"):
                if gone not in fields:
                    record.pop(gone, None)
        record.update(fields)
        if record["sampling"] is None:
            del record["sampling"]
        if kind == "voice" and "clip" in fields:
            data, sha, ms = clip_data
            same = [a for a in record["attempts"] if a.get("origin") == "clip" and a.get("sourceSha256") == sha]
            for take in same:
                if "locale" in fields:  # a resubmit with a new locale corrects the take's: its lines come out stale
                    take["locale"] = fields["locale"]
                if take["text"] != fields["clip"]["text"]:
                    _drop_prints(_order_dir(project, key), take)
                    take["text"] = fields["clip"]["text"]
                    take["revision"] = take.get("revision", 0) + 1  # lines made before this are stale
            if not same:
                new_id = max((a["id"] for a in record["attempts"]), default=0) + 1
                folder = _attempt_folder(new_id, None)
                target = paths.inside(_order_dir(project, key), folder + "/audio.wav")
                _write_bytes(target, data)
                take = {"id": new_id, "origin": "clip", "state": "new", "seed": None, "text": fields["clip"]["text"],
                        "sourceSha256": sha, "audioMs": ms, "dir": folder, "audio": folder + "/audio.wav",
                        "note": "", "createdAt": now, "prints": {}}
                if record.get("locale"):
                    take["locale"] = record["locale"]
                record["attempts"].append(take)
        if kind == "voice" and "print" in fields:
            data, sha = clip_data
            model = fields["print"]["model"]
            known = next((a for a in record["attempts"]
                          if a.get("origin") == "print" and a.get("sourceSha256") == sha and model in a["prints"]), None)
            if known is not None:
                check_choosable(known)  # a discarded one is refused, and nothing is stored
                if "locale" in fields:
                    known["locale"] = fields["locale"]
                spk = print_paths(project, key, known, model)[0]
                if not spk.is_file():  # lost: the same file (same sha256) puts it back
                    _write_bytes(spk, data)
                if record["chosen"] != known["id"]:
                    record["chosenHistory"].append(record["chosen"])
                    record["chosen"] = known["id"]
            else:
                new_id = max((a["id"] for a in record["attempts"]), default=0) + 1
                folder = _attempt_folder(new_id, None)
                target = paths.inside(_order_dir(project, key), "%s/prints/%s.spk" % (folder, model))
                _write_bytes(target, data)
                take = {"id": new_id, "origin": "print", "state": "new", "seed": None, "text": "",
                        "sourceSha256": sha, "dir": folder, "note": "", "createdAt": now,
                        "prints": {model: {"madeAt": now, "spkOnly": True}}}
                if record.get("locale"):
                    take["locale"] = record["locale"]
                record["attempts"].append(take)
                record["chosenHistory"].append(record["chosen"])  # importing a print is choosing it: nothing to audition
                record["chosen"] = new_id
        record["updatedAt"] = now
        if sample is not None:
            _add_sample_take(project, key, record, sample, order["sample"]["text"], now)
        fsutil.write_json(path, record)
    result = copy.deepcopy(record)
    if kind == "voice" and "designSheet" in order:
        result["warnings"] = [{"code": w.code, "params": dict(w.params)} for w in sheet.warnings(order["designSheet"])]
    elif sample is not None:
        result["warnings"] = []
    return result


def is_sample(order: dict) -> bool:
    """Whether a ``voice`` order record comes from a human sample (it has ``sample``) and not from a design sheet."""
    return order.get("type") == "voice" and "sample" in order


def _read_sample(audio: str) -> dict:
    """The sample file read whole: ``{"data", "sha256", "audioMs"}``. ``order.sample_unreadable`` (cannot be read),
    ``order.sample_too_big``, ``order.sample_not_wav`` (not a PCM WAV that `wave` reads) or ``order.sample_empty``."""
    limit = SAMPLE_MAX_MB * 1024 * 1024
    try:
        with open(audio, "rb") as fh:
            data = fh.read(limit + 1)
    except OSError as exc:
        raise GvoiceError("order.sample_unreadable", path=audio, reason=exc.strerror or str(exc))
    if len(data) > limit:
        raise GvoiceError("order.sample_too_big", path=audio, max=SAMPLE_MAX_MB)
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            rate, frames = w.getframerate(), w.getnframes()
            if rate < 1 or w.getnchannels() < 1:
                raise wave.Error("bad format")
    except (wave.Error, EOFError) as exc:
        raise GvoiceError("order.sample_not_wav", path=audio, reason=str(exc))
    if frames == 0:
        raise GvoiceError("order.sample_empty", path=audio)
    return {"data": data, "sha256": hashlib.sha256(data).hexdigest(), "audioMs": frames * 1000 // rate}


def _check_sample_unchanged(key: str, record: dict, sample: dict, text: str, locale: str) -> None:
    """``order.sample_changed`` when `record` has the take of this audio (same sha256) with another transcript or
    locale: those are not corrected without changing the audio. Runs before anything is written."""
    for a in record["attempts"]:
        if a.get("source") == "sample" and a.get("sha256") == sample["sha256"] \
                and (a.get("text") != text or a.get("locale") != locale):
            raise GvoiceError("order.sample_changed", order=key)


def _sample_checks(data: bytes, text: str, project: str) -> dict:
    """The checks of a sample take; any failure of the analysis is stored as an error, the take is saved anyway
    (as `worker._take` does)."""
    try:
        return checks.checks_of(io.BytesIO(data), text, checks.thresholds(project))
    except Exception:
        return {"error": "take.analysis_failed"}


def _write_bytes(path, data: bytes) -> None:
    """Write bytes via temp file + `os.replace` (the file is whole or absent). Here and not in `grun.fsutil`, which is
    vendored as it is (R3)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".", suffix=".tmp")
    try:
        fsutil.honour_umask(fd)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _add_sample_take(project: str, key: str, record: dict, sample: dict, text: str, now: str) -> None:
    """Append the take of a sample to `record` (under the order lock) and write its audio, unless a take with the same
    sha256 is there already. The audio goes first: a crash leaves a file no take refers to, never the reverse."""
    if any(a.get("source") == "sample" and a.get("sha256") == sample["sha256"] for a in record["attempts"]):
        return
    new_id = max((a["id"] for a in record["attempts"]), default=0) + 1
    folder = _attempt_folder(new_id, None)
    take = {"id": new_id, "state": "new", "seed": None, "text": text, "dir": folder, "audio": folder + "/audio.wav",
            "note": "", "createdAt": now, "source": "sample", "locale": record["locale"], "audioMs": sample["audioMs"],
            "prints": {}, "sha256": sample["sha256"],
            "checks": _sample_checks(sample["data"], text, project)}
    _write_bytes(paths.inside(_order_dir(project, key), take["audio"]), sample["data"])
    record["attempts"].append(take)


def check_count(count, base=None) -> None:
    """`count` must be an integer in 1..50 (``order.count_invalid``) and, with a base seed, ``base + count - 1`` must
    fit the seed range (``order.seed_range``). Raises before anything is stored."""
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 50:
        raise GvoiceError("order.count_invalid", min=1, max=50)
    if isinstance(base, int) and not isinstance(base, bool) and base + count - 1 >= SEED_LIMIT:
        raise GvoiceError("order.seed_range", seed=base, count=count, max=SEED_LIMIT - 1)


def attempt_specs(project: str, key: str, count: int = 1, *, seed=None) -> list:
    """Specs of `count` attempts to enqueue; never changes the stored order.

    A spec is ``{"seed", "text"}`` plus, for a ``voice``, ``"instruction"`` (from the design sheet) and, for a
    ``line``, ``"voice"`` (the line's current voice) and ``"reference"`` (that voice's current reference attempt id;
    ``order.voice_not_fixed`` without one).
    Seed: `seed` if given, else the order's, then ``seed + i`` for attempt i (0-based); with neither, a random
    integer in ``[0, 2**32)`` per attempt.
    Every spec also has ``"sampling"``: the effective values (`sampling.effective`: the order's over the project's
    over the catalog's; a line never takes its voice's), a copy per spec."""
    if seed is not None:
        _check_fields_of({"key": "x", "type": "line", "voice": "x", "text": "x", "seed": seed})
    order = get(project, key)
    if is_sample(order):
        raise GvoiceError("order.sample_no_takes", order=key)
    base = order.get("seed") if seed is None else seed
    check_count(count, base)
    if order["type"] == "voice":
        if "clip" in order or "print" in order:
            raise GvoiceError("order.clip_no_design", order=key)
        locale = order.get("locale")
        extra = {"instruction": sheet.instruction(order["designSheet"], locale), "text": order["testText"]}
        if locale is not None:
            extra["locale"] = locale
    else:
        extra = {"voice": order["voice"], "reference": _fixed_voice(project, order["voice"])[1],
                 "text": order["text"]}
        if order.get("readAsSpanish"):  # the voice may have been chosen again since the order was submitted
            locale = _reference_and_locale(project, order["voice"])[1]
            if locale != speech_locale.GALICIAN:
                raise GvoiceError("order.read_as_spanish_not_gl", voice=order["voice"], locale=locale or "-")
        if order.get("say"):
            extra["said"] = order["say"]
        if order.get("split"):
            extra["split"] = True
        if order.get("readAsSpanish"):
            extra["readAsSpanish"] = True
    effective = sampling.effective(project, order)
    return [dict(extra, seed=_rng.randrange(SEED_LIMIT) if base is None else base + i,
                 sampling=copy.deepcopy(effective)) for i in range(count)]


def attempt_for_entry(project: str, key: str, entry_id: int):
    """The attempt made by queue entry `entry_id` (a copy), or ``None``."""
    for item in get(project, key)["attempts"]:
        if item.get("queueEntry") == entry_id and type(entry_id) is int:
            return copy.deepcopy(item)
    return None


def attempt_dir(project: str, key: str, attempt: dict) -> Path:
    """Folder of an attempt record: its ``dir`` field, relative to the order folder (D25). Path only."""
    return paths.inside(_order_dir(project, key), attempt["dir"])


def attempt_audio(project: str, key: str, attempt: dict) -> Path:
    """Where the audio of an attempt record lives: its ``audio`` field (D25). Path only; nothing is read.
    A print-only take has none (``worker.take_without_audio``)."""
    if "audio" not in attempt:
        raise GvoiceError("worker.take_without_audio", take=attempt["id"], voice=key)
    return paths.inside(_order_dir(project, key), attempt["audio"])


PENDING_NAME = ".pending.wav"  # the pending audio of a take, in its ``attempts/q<entry>`` folder
PART_NAME = ".part%d.wav"  # a sentence of a ``split`` line, next to the pending audio (`worker._split_line`)
QUEUE_FOLDER = re.compile(r"q\d+")  # ``attempts/q<entry>``, the folder of a take made by a queue entry


def pending_audio_path(project: str, key: str, entry_id: int) -> Path:
    """Where the engine writes the audio of queue entry `entry_id` before it is final:
    ``attempts/q<entry>/.pending.wav`` (same folder as the final ``audio.wav``). Path only."""
    return _order_dir(project, key) / "attempts" / ("q%d" % int(entry_id)) / PENDING_NAME


def _attempt_folder(attempt_id: int, entry_id) -> str:
    return "attempts/%s" % ("q%d" % entry_id if entry_id is not None else attempt_id)


def _base_model(model) -> str:
    allowed = schema.load_schema("common")["$defs"]["baseModel"]["enum"]
    if model not in allowed:
        raise GvoiceError("order.print_model", model=str(model), models=", ".join(allowed))
    return model


def print_paths(project: str, key: str, attempt: dict, model: str) -> tuple:
    """``(spk, rvq)`` where the voice print of `attempt` for base model `model` lives:
    ``<attempt>/prints/<model>.spk|.rvq`` (D25). Path only; nothing is read."""
    _base_model(model)
    folder = attempt_dir(project, key, attempt)
    return (paths.inside(folder, "prints/%s.spk" % model), paths.inside(folder, "prints/%s.rvq" % model))


def missing_prints(project: str, key: str, attempt_id: int) -> list:
    """The models of the project's ``printModels`` (config order) for which take `attempt_id` of voice `key` lacks
    the ``.spk`` or the ``.rvq`` file on disk. A voice order only."""
    order = get(project, key)
    _is_type(order, "voice")
    attempt = _attempt(order, attempt_id)
    models = projects.get(project)["config"]["printModels"]
    if attempt.get("origin") == "print":  # imported as it is: there is no audio to make another print from
        return []
    return [m for m in models if not all(p.is_file() for p in print_paths(project, key, attempt, m))]


def check_record(verdict: str, reasons=(), warnings=(), metrics=None, verifier: str = "") -> dict:
    """The ``check`` of a take (0.3.0): what the take filter said of it. `verdict` is ``pass``, ``fail``, ``error``
    (it could not judge; `reasons` says why) or ``off`` (the machine profile has the filter off)."""
    return {"verdict": verdict, "reasons": copy.deepcopy(list(reasons)), "warnings": copy.deepcopy(list(warnings)),
            "metrics": copy.deepcopy(metrics or {}), "verifier": verifier, "at": _now()}


def set_check(project: str, key: str, attempt_id: int, check: dict) -> dict:
    """Store `check` (`check_record`) on take `attempt_id`, replacing the one it has. Returns the attempt (a copy)."""
    def change(order):
        item = _attempt(order, attempt_id)
        item["check"] = copy.deepcopy(check)
        return copy.deepcopy(item)

    return _modify(project, key, change)


def add_attempt(project: str, key: str, spec: dict, entry_id=None) -> int:
    """Append an attempt in state ``new`` (used by the worker after generating); returns its id.

    Ids are sequential from 1. `spec` needs ``seed`` and ``text`` plus ``instruction`` (voice) or ``reference``
    (line: the attempt id of the reference take it was made with, which must exist in the spec's ``voice``, the voice
    it was made for; recorded on the attempt, and the line's current voice when the spec has none).
    The audio is ``<dir>/audio.wav`` (``attempts/<id>`` or, with `entry_id`, ``attempts/q<entry>``); with `entry_id`
    the attempt records ``queueEntry`` and the call is idempotent per entry (an existing one's id is returned).
    ``result``, an `EngineResult` (or its dict), is stored as the D16 metadata: ``device``, ``engineVersion``,
    ``engineCommit``, ``model``, ``durationMs``, ``audioMs``, ``loadMs`` and ``command``; the seed stored is the
    spec's, and so are ``sampling`` (the effective values), ``checks`` and ``sha256`` (0.4.2, `checks.for_take`) and
    ``check`` (`check_record`), when the spec has them. Nothing is read or written on disk: the audio is the caller's job."""
    if entry_id is not None and (type(entry_id) is not int or entry_id < 1):
        raise GvoiceError("order.spec_invalid", missing="entry_id")
    current = get(project, key)
    kind = current["type"]
    needed = ("seed", "text", "instruction" if kind == "voice" else "reference")
    missing = [k for k in needed if k not in spec]
    if missing:
        raise GvoiceError("order.spec_invalid", missing=", ".join(missing))
    _check_fields_of({"key": "x", "type": "line", "voice": "x", "text": "x", "seed": spec["seed"]})
    if not isinstance(spec["text"], str) or (kind == "voice" and not isinstance(spec["instruction"], str)):
        raise GvoiceError("order.spec_invalid", missing="text")
    if kind == "line":
        line_voice = spec.get("voice", current["voice"])  # the voice the take was made for, not the current one
        if not isinstance(line_voice, str):
            raise GvoiceError("order.spec_invalid", missing="voice")
        voice = _voice_order(project, line_voice)
        if type(spec["reference"]) is not int or not any(a["id"] == spec["reference"] for a in voice["attempts"]):
            raise GvoiceError("order.reference_unknown", reference=str(spec["reference"]), voice=line_voice)
    result = spec.get("result")
    if result is not None and not isinstance(result, dict):
        result = dict(vars(result))

    def change(order):
        if entry_id is not None:
            for item in order["attempts"]:
                if item.get("queueEntry") == entry_id:
                    return item["id"]
        new_id = max((a["id"] for a in order["attempts"]), default=0) + 1
        folder = _attempt_folder(new_id, entry_id)
        record = {"id": new_id, "state": "new", "seed": spec["seed"], "text": spec["text"], "dir": folder,
                  "audio": folder + "/audio.wav", "note": "", "createdAt": _now()}
        if kind == "voice":
            record["origin"] = "design"
            record["instruction"] = spec["instruction"]
            record["prints"] = {}
        else:
            record["voice"] = line_voice
            record["reference"] = spec["reference"]
            if spec.get("referenceRevision"):  # the reference take's revision when the line was made
                record["referenceRevision"] = spec["referenceRevision"]
            if spec.get("said"):  # what the engine was given, when it is not the text
                record["said"] = spec["said"]
            if spec.get("split"):
                record["split"] = True
            if spec.get("readAsSpanish"):  # a gl-ES take the engine read in its Spanish mode
                record["readAsSpanish"] = True
        if isinstance(spec.get("sampling"), dict):  # the effective values (a sample take has none)
            record["sampling"] = copy.deepcopy(spec["sampling"])
        if isinstance(spec.get("checks"), dict):  # 0.4.2: metrics and warnings of the audio (or its error)
            record["checks"] = copy.deepcopy(spec["checks"])
        if isinstance(spec.get("sha256"), str):
            record["sha256"] = spec["sha256"]
        if isinstance(spec.get("check"), dict):  # the filter is off: there is no ``check`` job for this take
            record["check"] = copy.deepcopy(spec["check"])
        if spec.get("locale"):  # the language the take was spoken in (a line: its reference take's)
            record["locale"] = spec["locale"]
        if entry_id is not None:
            record["queueEntry"] = entry_id
        paths.inside(_order_dir(project, key), record["audio"])
        for name, field in (("device", "device"), ("engine_version", "engineVersion"),
                            ("engine_commit", "engineCommit"), ("model", "model"), ("duration_ms", "durationMs"),
                            ("audio_ms", "audioMs"), ("load_ms", "loadMs")):
            if result and result.get(name) is not None:
                record[field] = result[name]
        if result and isinstance(result.get("command"), list) and all(isinstance(a, str) for a in result["command"]):
            record["command"] = list(result["command"])
        order["attempts"].append(record)
        return new_id

    return _modify(project, key, change)


def set_prints(project: str, key: str, attempt_id: int, model: str, result=None, *, text=None) -> dict:
    """Record that the voice print of take `attempt_id` for base model `model` was made (the worker, F1.5): stores
    ``prints[model]`` with the D16 metadata of `result` (an `EngineResult` or its dict). Returns the attempt (a copy).
    The ``.spk`` and ``.rvq`` files are the caller's job. With `text` (the one the print was made with): if the take
    has another one by now, the files of `model` are deleted and ``order.print_text_changed`` is raised. A voice order
    only."""
    _base_model(model)
    if result is not None and not isinstance(result, dict):
        result = dict(vars(result))

    def change(order):
        _is_type(order, "voice")
        item = _attempt(order, attempt_id)
        if text is not None and item["text"] != text:
            for path in print_paths(project, key, item, model):
                path.unlink(missing_ok=True)
            raise GvoiceError("order.print_text_changed", take=attempt_id, voice=key)
        meta = {"madeAt": _now()}
        for name, field in (("device", "device"), ("engine_version", "engineVersion"),
                            ("engine_commit", "engineCommit"), ("duration_ms", "durationMs")):
            if result and result.get(name) is not None:
                meta[field] = result[name]
        item.setdefault("prints", {})[model] = meta
        return copy.deepcopy(item)

    return _modify(project, key, change)


def set_replay(project: str, key: str, attempt_id: int, replay: dict) -> dict:
    """Store ``replay`` (``{at, device, sha256, same}``, the last one) on take `attempt_id`; returns the take (a copy)."""
    def change(order):
        item = _attempt(order, attempt_id)
        item["replay"] = copy.deepcopy(replay)
        return copy.deepcopy(item)

    return _modify(project, key, change)


def rate(project: str, key: str, attempt_id: int, *, yes=(), no=(), clear=(), note=None, clear_note=False) -> dict:
    """Fill the listening sheet of take `attempt_id` (a sample take too): mark criteria ``yes``/``no``, ``clear``
    marks (back to "not heard"), set the ``note`` or drop it (`clear_note`). Every ``yes``/``no`` id must be an
    effective criterion of the project (``listening.criterion_unknown``); a ``clear`` id may also be one the take
    has a mark for (a criterion dropped from the configuration). An id in both ``yes`` and ``no`` is
    ``listening.mark_conflict``. An emptied sheet is removed. Returns the take (a copy)."""
    yes, no, clear = list(yes), list(no), list(clear)
    listening.check_ids(project, yes + no)
    both = [i for i in yes if i in no]
    if both:
        raise GvoiceError("listening.mark_conflict", ids=", ".join(dict.fromkeys(both)))
    if note is not None and not isinstance(note, str):
        raise GvoiceError("order.note_invalid")

    def change(order):
        item = _attempt(order, attempt_id)
        card = item.get("listening") or {}
        old = card.get("marks") or {}
        listening.check_ids(project, [i for i in clear if i not in old])
        marks = dict(card.get("marks") or {})
        for ids, value in ((yes, "yes"), (no, "no")):
            for i in ids:
                marks[i] = value
        for i in clear:
            marks.pop(i, None)
        text = "" if clear_note else card.get("note", "") if note is None else note
        if marks or text:
            item["listening"] = {"marks": marks, "note": text, "at": _now()}
        else:
            item.pop("listening", None)
        return copy.deepcopy(item)

    return _modify(project, key, change)


def mark(project: str, key: str, attempt_id: int, state: str) -> dict:
    """Set an attempt's state (new|candidate|discarded); the chosen one cannot be discarded."""
    if state not in STATES:
        raise GvoiceError("order.state_invalid", state=str(state), states=", ".join(STATES))

    def change(order):
        item = _attempt(order, attempt_id)
        if state == "discarded" and order["chosen"] == attempt_id:
            raise GvoiceError("order.discard_chosen", attempt=attempt_id)
        item["state"] = state
        return copy.deepcopy(item)

    return _modify(project, key, change)


def note(project: str, key: str, attempt_id: int, text: str) -> dict:
    """Replace an attempt's note (``""`` clears it)."""
    if not isinstance(text, str):
        raise GvoiceError("order.note_invalid")

    def change(order):
        item = _attempt(order, attempt_id)
        item["note"] = text
        return copy.deepcopy(item)

    return _modify(project, key, change)


def check_choosable(attempt: dict) -> None:
    """The one eligibility rule: a discarded attempt and one without audio yet (no ``audioMs`` from the engine)
    cannot be chosen (raises, else returns). A print-only take never has audio and can be chosen."""
    if attempt["state"] == "discarded":
        raise GvoiceError("order.choose_discarded", attempt=attempt["id"])
    if "audioMs" not in attempt and attempt.get("origin") != "print":
        raise GvoiceError("order.choose_no_audio", attempt=attempt["id"])


def filter_block(attempt: dict):
    """Why the take filter keeps `attempt` from being elected, as ``{"code", "params"}`` of the error, or ``None``.
    Only a take the queue generated (``queueEntry``) goes through the filter; ``pass`` is elected, and so is anything
    when the machine profile has ``check: off``. A take stored as ``off`` (generated with the filter off) has not been
    judged: with the filter on it is unchecked."""
    if "queueEntry" not in attempt:
        return None
    check = attempt.get("check")
    verdict = check.get("verdict") if isinstance(check, dict) else None
    if verdict == "pass" or limits.load_machine().get("check") == "off":
        return None
    if verdict in (None, "off"):
        return {"code": "order.choose_unchecked", "params": {"attempt": attempt["id"]}}
    reasons = ", ".join(dict.fromkeys(r["code"] for r in check.get("reasons", ()))) or "-"
    return {"code": "order.choose_failed",
            "params": {"attempt": attempt["id"], "verdict": verdict, "reasons": reasons}}


def take_gate(attempt: dict) -> dict:
    """What the interface is told about the take filter: ``{"playable", "eligible", "verdict"}``. A take can be heard
    when `filter_block` lets it through or it was accepted with ``--force``; it can be chosen without ``--force``
    only when `filter_block` lets it through (`eligible`). `verdict` is ``None`` for a take the filter
    never judges, else ``pass``, ``fail``, ``error``, ``off`` (filter off) or ``unchecked``."""
    verdict = None
    if "queueEntry" in attempt:
        check = attempt.get("check")
        verdict = check.get("verdict") if isinstance(check, dict) else None
        if verdict is None or (verdict == "off" and limits.load_machine().get("check") != "off"):
            verdict = "unchecked"
    eligible = filter_block(attempt) is None
    return {"playable": bool(attempt.get("forced")) or eligible, "eligible": eligible, "verdict": verdict}


def choose(project: str, key: str, attempt_id: int, *, force: bool = False) -> dict:
    """Choose an attempt; returns ``{"old": id|None, "new": id}``. For a voice it makes the take the reference
    (the worker then makes its prints: F1.5). When the take has a "no" on an eliminatory criterion of its listening
    sheet, the result also has ``warnings`` (``[{code: "listening.eliminatory_failed", params: {ids}}]``; absent else).

    The previous chosen (even ``None``) is pushed to ``chosenHistory``. A discarded attempt and one without audio
    (print-only takes apart) cannot be chosen. Choosing the already chosen attempt changes nothing (``old == new``,
    no push).

    A take the filter blocks (`filter_block`) raises ``order.choose_unchecked`` or ``order.choose_failed`` unless
    `force`, which stores ``forced`` and ``forcedReason`` on it and adds ``forced`` (the reason) to the result. The
    already chosen take is not asked again: choosing it elects nothing new."""
    def change(order):
        item = _attempt(order, attempt_id)
        check_choosable(item)
        old = order["chosen"]
        blocked = filter_block(item)
        if blocked and force:
            if not (old == attempt_id and item.get("forced")):  # the chosen take already forced: nothing new
                item["forced"], item["forcedReason"] = True, copy.deepcopy(blocked)
        elif blocked and old != attempt_id:
            raise GvoiceError(blocked["code"], **blocked["params"])
        elif (item.get("check") or {}).get("verdict") == "pass":  # an older --force no longer says anything
            item.pop("forced", None)
            item.pop("forcedReason", None)
        if old != attempt_id:
            order["chosenHistory"].append(old)
            order["chosen"] = attempt_id
        result = {"old": old, "new": attempt_id}
        if blocked and force:
            result["forced"] = blocked
        warned = listening.warnings(project, item)  # a "no" on an eliminatory criterion warns, never blocks
        if warned:
            result["warnings"] = warned
        return result

    return _modify(project, key, change)


def undo(project: str, key: str, *, force: bool = False) -> dict:
    """Pop the last chosen from the history (may be ``None``); returns ``{"old", "new"}``.

    Errors with ``order.history_empty`` if there is nothing to undo and ``order.undo_discarded`` if the previous
    chosen is discarded. If the filter blocks it (`filter_block`) and it was not chosen with ``--force`` for that same
    reason, it errors with ``order.undo_unchecked`` or ``order.undo_failed`` unless `force`, which stores ``forced``
    and ``forcedReason`` as `choose` does (the codes there are those of `filter_block`) and adds ``forced`` to the
    result. Undoing a voice goes back to the previous reference: its prints are still beside the take
    if they were made, so no work is repeated (see `missing_prints`)."""
    def change(order):
        if not order["chosenHistory"]:
            raise GvoiceError("order.history_empty", order=order["key"])
        old = order["chosen"]
        target = order["chosenHistory"][-1]
        blocked = None
        if target is not None:
            item = _attempt(order, target)
            if item["state"] == "discarded":
                raise GvoiceError("order.undo_discarded", attempt=target)
            blocked = filter_block(item)
            if blocked and force:
                item["forced"], item["forcedReason"] = True, copy.deepcopy(blocked)
            elif blocked and item.get("forcedReason") != blocked:
                raise GvoiceError(blocked["code"].replace("choose_", "undo_"), **blocked["params"])
        order["chosenHistory"].pop()
        order["chosen"] = target
        result = {"old": old, "new": target}
        if blocked and force:
            result["forced"] = blocked
        return result

    return _modify(project, key, change)


def get(project: str, key: str) -> dict:
    """The order record (a fresh copy); ``order.unknown`` if it does not exist."""
    projects.get(project)
    return _read(project, key)


def detail(project: str, key: str) -> dict:
    """`get` as the order route of the API answers it: every take with its ``gate`` (`take_gate`)."""
    record = get(project, key)
    for item in record["attempts"]:
        item["gate"] = take_gate(item)
    return record


def reference(project: str, voice: str):
    """The current reference attempt id of voice `voice` (its chosen take), or ``None`` if it is not fixed."""
    return _voice_order(project, voice)["chosen"]


def is_stale(project: str, key: str) -> bool:
    """Whether the chosen attempt of line `key` is stale (D10): it was made for another voice than the line's
    current one, with a reference take that is not that voice's current reference, in another locale than that
    take's, or before its text was last corrected (``revision``). Calculated each time, never stored. ``False`` when the line has no chosen attempt."""
    order = get(project, key)
    _is_type(order, "line")
    if order["chosen"] is None:
        return False
    return _stale(order, *_reference_and_locale(project, order["voice"]))


def _reference_and_locale(project: str, voice: str) -> tuple:
    """``(current reference id, locale of that take, its revision)`` of voice `voice` (locale ``None`` if the take is
    not among its attempts: its lines then come out stale, no error). The locale is the take's, not the voice
    order's now: a line is spoken with its reference's locale, so a design voice resubmitted with another locale
    but the same take leaves its lines current (they would come out the same if regenerated)."""
    record = _voice_order(project, voice)
    current = record["chosen"]
    found = next((a for a in record["attempts"] if a["id"] == current), None) if current is not None else None
    if found is None:
        return current, None, 0
    return current, found.get("locale"), found.get("revision", 0)


def _stale(order: dict, current, locale=None, revision=0) -> bool:
    """`order` (a line with a chosen attempt) against the current reference `current` of its voice and that take's
    ``locale``:
    stale if the attempt was made for another voice (an old attempt without ``voice`` counts as the line's), with
    another take, in another locale (an attempt without ``locale`` was made with none) or with an older text of that
    take (an attempt without ``referenceRevision`` was made with revision 0)."""
    attempt = _attempt(order, order["chosen"])
    return (attempt.get("voice", order["voice"]) != order["voice"] or attempt.get("reference") != current
            or attempt.get("locale") != locale or attempt.get("referenceRevision", 0) != revision)


def stale_lines(project: str, voice: str) -> list:
    """Keys (sorted) of the lines whose current voice is `voice` and whose chosen attempt is stale."""
    reference_now = _reference_and_locale(project, voice)
    return [r["key"] for r in list_orders(project, type="line")
            if r["voice"] == voice and r["chosen"] is not None and _stale(r, *reference_now)]


def list_orders(project: str, type: str | None = None, chosen: bool | None = None) -> list:
    """Orders of a project sorted by key. `type` keeps one type (``voice`` or ``line``); `chosen` True/False keeps
    only orders with/without a chosen attempt."""
    if type is not None and type not in TYPES:
        raise GvoiceError("order.type_invalid", type=str(type), types=", ".join(TYPES))
    projects.get(project)
    base = paths.project_data_dir(project) / "orders"
    found = []
    for folder, _dirs, files in os.walk(base):
        if _ORDER_FILE not in files or os.path.basename(folder) != _MARK:
            continue
        file = Path(folder) / _ORDER_FILE
        try:
            record = _shape(fsutil.read_json(file), file)
        except (OSError, ValueError):
            raise GvoiceError("order.corrupt", path=str(file))
        if type is not None and record["type"] != type:
            continue
        if chosen is not None and (record["chosen"] is not None) != chosen:
            continue
        found.append(record)
    return sorted(found, key=lambda r: r["key"])
