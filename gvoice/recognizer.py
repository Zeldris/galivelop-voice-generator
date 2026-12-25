"""The phoneme recogniser as an external process (0.5.0, P6): one process per batch, JSON in on stdin, phonemes out.

The command is ``<datos>/engine/verif/venv/bin/python <repo>/verif/phonemes.py --model <datos>/engine/verif/phonemes``
(the take filter's venv and ``GVOICE_VERIF_HOME``; `instalar.sh --verif` fetches the model). ``GVOICE_PHONEMES_SCRIPT``
names a script that replaces interpreter and recogniser and runs with this interpreter (tests, `tests/fake_phonemes.py`).
Nothing is imported from ``verif/``.

The process is handled as in `gvoice.verifier`: its own group, killed on cancel, on the time limit or on an error of
`on_tick`; under Flatpak it goes through ``flatpak-spawn --host`` and `verifier.HOST_SUPERVISOR`. Nothing but a complete
answer counts: anything else raises `RecognizerError` (``recognizer.missing|failed|timeout|bad_output``).

`recognize` returns what `gvoice.phoneme_audit.audit_chunk` takes as `heard`: ``(phoneme, start_s, end_s)`` tuples with
the stress and length marks taken off.
"""
from __future__ import annotations

import json
import math
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional

from . import machine_lock, verifier
from .engine import Cancelled
from .errors import GvoiceError

SCRIPT_ENV = "GVOICE_PHONEMES_SCRIPT"
SCRIPT = Path(__file__).resolve().parent.parent / "verif" / "phonemes.py"
# time limit of a batch: loading the model, plus each second of audio. Measured on the Deck (2026-12-10,
# docs/investigacion/2026-12-10-reconocedor-deck.md): the factor leaves a wide margin
TIMEOUT_BASE_S, TIMEOUT_PER_AUDIO_S = 600.0, 10.0
MARKS = str.maketrans("", "", "ˈˌːˑ:")  # stress and length


class RecognizerError(GvoiceError):
    """The recogniser gave no usable phonemes; `code` is ``recognizer.*``."""


def model_dir() -> Path:
    return verifier.verif_home() / "phonemes"


def engine_command(script_env: str, script: Path, timeout_s: float, error: type, prefix: str) -> list:
    """The argv of one run of a script of ``verif/`` that takes the model folder; `error` ``<prefix>.missing`` if venv,
    script or model are not there. `script_env` names the variable that replaces interpreter and script."""
    override = os.environ.get(script_env)
    if override:
        if not os.path.isfile(override):
            raise error(prefix + ".missing", path=override)
        return [sys.executable, override]
    home = Path(os.path.abspath(verifier.verif_home()))
    python, host = home / "venv" / "bin" / "python", verifier.in_flatpak()
    # in a Flatpak the venv's python links to an interpreter of the host, which may not resolve in the sandbox
    if not (os.path.lexists(python) if host else os.path.isfile(python) and os.access(python, os.X_OK)):
        raise error(prefix + ".missing", path=str(python))
    model = Path(os.path.abspath(model_dir()))
    for needed in (script, model / "pytorch_model.bin", model / "config.json", model / "vocab.json"):
        if not needed.is_file():
            raise error(prefix + ".missing", path=str(needed))
    argv = [str(python), str(script), "--model", str(model)]
    if not host:
        return argv
    return (["flatpak-spawn", "--host", "--watch-bus", str(python), "-c", verifier.HOST_SUPERVISOR,
             str(math.ceil(timeout_s) + verifier.HOST_MARGIN_S), str(verifier.HOST_KILL_AFTER_S)] + argv)


def command(timeout_s: float) -> list:
    """The argv of one run; `RecognizerError` ``recognizer.missing`` if venv, script or model are not there."""
    return engine_command(SCRIPT_ENV, SCRIPT, timeout_s, RecognizerError, "recognizer")


def normalise(heard) -> list:
    """``(phoneme, start_s, end_s)`` tuples without stress or length marks; what was only a mark is left out."""
    out = []
    for token, start, end in heard:
        token = token.translate(MARKS)
        if token:
            out.append((token, float(start), float(end)))
    return out


def _number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _heard(result) -> list:
    """The phonemes of one result; ValueError if it does not have the shape of the contract."""
    if not isinstance(result, dict) or not isinstance(result.get("phonemes"), list):
        raise ValueError("a result without a list of phonemes")
    last = 0.0
    for item in result["phonemes"]:
        if not (isinstance(item, list) and len(item) == 3 and isinstance(item[0], str) and item[0]
                and _number(item[1]) and _number(item[2]) and last <= item[1] <= item[2]):
            raise ValueError("not a [phoneme, start_s, end_s] in order: %.80r" % (item,))
        last = item[1]
    return normalise(result["phonemes"])


def _parse(raw: bytes, ids: list) -> dict:
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=verifier._unique_keys)
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("results"), list):
            raise ValueError('expected {"version": 1, "results": [...]}')
        got = [r.get("id") if isinstance(r, dict) else None for r in data["results"]]
        if not all(isinstance(i, str) for i in got) or sorted(got) != sorted(ids):
            raise ValueError("ids asked %s, answered %s" % (ids, got))
        return {r["id"]: _heard(r) for r in data["results"]}
    except (ValueError, OverflowError, RecursionError) as exc:
        raise RecognizerError("recognizer.bad_output", reason=str(exc))


def batch_timeout_s(batch) -> float:
    """The time limit of one run over `batch` (items with ``audio``)."""
    return TIMEOUT_BASE_S + TIMEOUT_PER_AUDIO_S * sum(verifier._audio_seconds(i["audio"]) for i in batch)


def recognize(items, timeout_s: Optional[float] = None, should_cancel: Callable[[], bool] = lambda: False,
              on_tick: Optional[Callable[[subprocess.Popen], None]] = None) -> dict:
    """Hear a batch of ``{"id", "audio"}`` and return ``{id: [(phoneme, start_s, end_s)]}``. Without `timeout_s` the
    limit is `batch_timeout_s` of the batch.

    Ids must be different (`ValueError`). An empty batch starts nothing. Raises `RecognizerError` or `Cancelled`."""
    batch = [{"id": i["id"], "audio": os.path.abspath(i["audio"])} for i in items]
    ids = [i["id"] for i in batch]
    if len(set(ids)) != len(ids):
        raise ValueError("repeated id in the batch: %r" % ids)
    if not batch:
        return {}
    if timeout_s is None:
        timeout_s = batch_timeout_s(batch)
    argv = command(timeout_s)
    out = run_engine(argv, batch, timeout_s, should_cancel, on_tick, RecognizerError, "recognizer")
    return _parse(out, ids)


def run_engine(argv: list, items: list, timeout_s: float, should_cancel: Callable[[], bool],
               on_tick: Optional[Callable[[subprocess.Popen], None]], error: type, prefix: str) -> bytes:
    """Run one batch of an external engine (``{"version": 1, "items": [...]}`` on stdin) in its own group, which is
    killed on cancel, on the time limit or on an error of `on_tick`; its stdout, only if it exits with 0. Raises
    `error` ``<prefix>.missing|failed|timeout`` or `Cancelled`."""
    with tempfile.TemporaryDirectory(prefix="gvoice-%s-" % prefix) as tmp:
        work = Path(tmp)
        stdin, stdout, stderr = work / "stdin.json", work / "stdout.json", work / "stderr.txt"
        stdin.write_text(json.dumps({"version": 1, "items": items}, ensure_ascii=False), encoding="utf-8")
        with open(stdin, "rb") as sin, open(stdout, "wb") as sout, open(stderr, "wb") as serr:
            deadline = time.monotonic() + timeout_s
            try:
                proc = subprocess.Popen(argv, stdin=sin, stdout=sout, stderr=serr, start_new_session=True,
                                        pass_fds=machine_lock.held_fds())
            except FileNotFoundError:
                raise error(prefix + ".missing", path=argv[0])
            except OSError as exc:
                raise error(prefix + ".failed", message="cannot start %s: %s" % (argv[0], exc))
            try:
                while proc.poll() is None:
                    if should_cancel():
                        raise Cancelled()
                    if time.monotonic() >= deadline:
                        raise error(prefix + ".timeout", seconds="%g" % timeout_s)
                    if on_tick is not None:
                        on_tick(proc)
                    time.sleep(verifier.TICK_S)
            finally:
                if proc.poll() is None:
                    verifier._kill_group(proc)
                else:  # the leader is gone; its children must not outlive it
                    verifier._signal_group(proc, signal.SIGKILL)
        if proc.returncode != 0:
            raise error(prefix + ".failed", message="exit code %s: %s" % (
                proc.returncode, verifier._tail(stderr) or "(no stderr)"))
        return stdout.read_bytes()
