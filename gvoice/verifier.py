"""The take filter as an external process (0.3.0, C5): one process per batch, JSON in on stdin, verdicts on stdout.

The command is ``<datos>/engine/verif/venv/bin/python <repo>/verif/gvoice_check.py`` (``GVOICE_VERIF_HOME`` moves the
folder, as in the filter). ``GVOICE_VERIF_SCRIPT`` names a script that replaces both and runs with this interpreter,
without venv or host (tests, `tests/fake_verif.py`). Nothing is imported from ``verif/``.

Nothing but a complete answer counts: exit code 0, stdout that is exactly one JSON document valid under
``check-result.schema.json`` and one result per requested id, no repeated or unknown ones. Anything else raises
`VerifierError` (``verifier.missing|failed|timeout|bad_output``), so no take can pass by omission.

The process runs in its own session: cancelling, the time limit and any error raised by `on_tick` (the memory watchdog
of the engine fits there) kill its whole group. It inherits the machine lock descriptor, as the engine does.

Flatpak: the venv belongs to the host, so the command goes through ``flatpak-spawn --host``. Signals sent here reach
only the host command, not its children, and SIGKILL is not forwarded at all: the host command is therefore
`HOST_SUPERVISOR`, which runs the filter in its own group, passes SIGTERM on to all of it (SIGKILL `HOST_KILL_AFTER_S`
later), kills what is left when the filter ends and ends it by itself if this side dies. It does not use ``timeout``:
not every implementation signals the whole group. The environment does not cross either, so the folders go as ``--env``. The audio paths
must be visible from the host (not under the sandbox's ``/tmp``)."""
from __future__ import annotations

import contextlib
import json
import math
import os
import signal
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from typing import Callable, Optional

from . import machine_lock, paths, schema
from .engine import Cancelled
from .errors import GvoiceError

SCRIPT_ENV = "GVOICE_VERIF_SCRIPT"
HOME_ENV = "GVOICE_VERIF_HOME"
SCRIPT = Path(__file__).resolve().parent.parent / "verif" / "gvoice_check.py"
HOST_ENV = ("GVOICE_WHISPER_CLI", "GVOICE_WHISPER_MODEL", "GVOICE_WHISPER_MODEL_GL")  # forwarded if set
# time limit of a batch: loading the models, plus each take and each second of its audio (the filter takes about 64 s of
# CPU per minute of audio, docs/plan.md 0.3.0 "Riesgos", 2026-11-24: the factor leaves a wide margin)
TIMEOUT_BASE_S, TIMEOUT_TAKE_S, TIMEOUT_PER_AUDIO_S = 600.0, 60.0, 5.0
TICK_S = 0.05
KILL_GRACE_S = 3.0  # more than HOST_KILL_AFTER_S: flatpak-spawn lives while the host command does
HOST_KILL_AFTER_S = 1
HOST_MARGIN_S = 10  # the host limit is the backstop: ours expires first
STDERR_LINES, STDERR_CHARS = 15, 1500
# argv: limit in seconds, grace before SIGKILL, command...
HOST_SUPERVISOR = """
import os, signal, subprocess, sys
class Stop(Exception): pass
def stop(*_): raise Stop
for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
    signal.signal(sig, stop)
def end(child, sig):
    try: os.killpg(child.pid, sig)
    except ProcessLookupError: pass
child = subprocess.Popen(sys.argv[3:], start_new_session=True)
try:
    code = child.wait(float(sys.argv[1]))
except (Stop, subprocess.TimeoutExpired):
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, signal.SIG_IGN)
    end(child, signal.SIGTERM)
    try: child.wait(float(sys.argv[2]))
    except subprocess.TimeoutExpired: pass
    code = 124
finally:
    end(child, signal.SIGKILL)
sys.exit(code if code >= 0 else 128 - code)
"""


class VerifierError(GvoiceError):
    """The filter gave no usable verdicts; `code` is ``verifier.*``."""


def in_flatpak() -> bool:
    """The same signs `instalar.sh` looks at."""
    return os.path.exists("/.flatpak-info") or bool(os.environ.get("FLATPAK_ID"))


def verif_home() -> Path:
    explicit = os.environ.get(HOME_ENV)
    return Path(explicit) if explicit else paths.engine_dir() / "verif"


def command(timeout_s: float) -> list:
    """The argv of one run; `VerifierError` ``verifier.missing`` if the venv or the script are not there."""
    override = os.environ.get(SCRIPT_ENV)
    if override:
        if not os.path.isfile(override):
            raise VerifierError("verifier.missing", path=override)
        return [sys.executable, override]
    home = Path(os.path.abspath(verif_home()))
    python, host = home / "venv" / "bin" / "python", in_flatpak()
    # in a Flatpak the venv's python links to an interpreter of the host, which may not resolve in the sandbox
    if not (os.path.lexists(python) if host else os.path.isfile(python) and os.access(python, os.X_OK)):
        raise VerifierError("verifier.missing", path=str(python))
    if not SCRIPT.is_file():
        raise VerifierError("verifier.missing", path=str(SCRIPT))
    argv = [str(python), str(SCRIPT)]
    if not host:
        return argv
    env = {"GVOICE_DATA_HOME": os.path.abspath(paths.data_dir()), HOME_ENV: str(home),
           "GVOICE_MODELS_HOME": os.path.abspath(paths.models_dir())}
    env.update((name, os.environ[name]) for name in HOST_ENV if os.environ.get(name))
    return (["flatpak-spawn", "--host", "--watch-bus"] + ["--env=%s=%s" % pair for pair in env.items()]
            + [str(python), "-c", HOST_SUPERVISOR, str(math.ceil(timeout_s) + HOST_MARGIN_S), str(HOST_KILL_AFTER_S)]
            + argv)


def _signal_group(proc, sig) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, sig)


def _kill_group(proc: subprocess.Popen) -> None:
    _signal_group(proc, signal.SIGTERM)
    with contextlib.suppress(subprocess.TimeoutExpired):
        proc.wait(KILL_GRACE_S)
    _signal_group(proc, signal.SIGKILL)  # also whatever the leader left behind
    proc.wait()


def _tail(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    return "\n".join(text.strip().splitlines()[-STDERR_LINES:])[-STDERR_CHARS:]


def _unique_keys(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("repeated key in a JSON object")
    return found


def _parse(raw: bytes, ids: list) -> dict:
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError) as exc:
        raise VerifierError("verifier.bad_output", reason=str(exc))
    errors = schema.validate(data, schema.load_schema("check-result"))
    if errors:
        raise VerifierError("verifier.bad_output", errors=errors, reason="check-result.schema.json")
    got = [r["id"] for r in data["results"]]
    problems = [("missing", [i for i in ids if i not in got]), ("unknown", sorted(set(got) - set(ids))),
                ("repeated", sorted({i for i in got if got.count(i) > 1}))]
    reason = "; ".join("%s ids: %s" % (name, ", ".join(found)) for name, found in problems if found)
    if reason:
        raise VerifierError("verifier.bad_output", reason=reason)
    return {r["id"]: r for r in data["results"]}


def _audio_seconds(path: str) -> float:
    """The length of a take; of a file `wave` cannot read, as if it were 16-bit mono at 24 kHz; 0 if there is none."""
    try:
        with wave.open(path, "rb") as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError, OSError, ZeroDivisionError):
        try:
            return os.path.getsize(path) / 48000
        except OSError:
            return 0.0


def batch_timeout_s(batch) -> float:
    """The time limit of one run over `batch` (items with ``audio``)."""
    return TIMEOUT_BASE_S + sum(TIMEOUT_TAKE_S + TIMEOUT_PER_AUDIO_S * _audio_seconds(i["audio"]) for i in batch)


def check(items, timeout_s: Optional[float] = None, should_cancel: Callable[[], bool] = lambda: False,
          on_tick: Optional[Callable[[subprocess.Popen], None]] = None) -> dict:
    """Judge a batch of ``{"id", "audio", "text", "locale"}`` and return ``{id: result}`` (check-result.schema.json).
    Without `timeout_s` (or with one that is NaN or infinite) the limit is `batch_timeout_s` of the batch.

    Ids must be different (`ValueError`). An empty batch starts nothing. Raises `VerifierError` or `Cancelled`."""
    batch = [{"id": i["id"], "audio": os.path.abspath(i["audio"]), "text": i["text"], "locale": i["locale"]}
             for i in items]
    ids = [i["id"] for i in batch]
    if len(set(ids)) != len(ids):
        raise ValueError("repeated id in the batch: %r" % ids)
    if not batch:
        return {}
    if timeout_s is None or isinstance(timeout_s, bool) or not math.isfinite(timeout_s):  # NaN and inf are no limit
        timeout_s = batch_timeout_s(batch)
    argv = command(timeout_s)
    with tempfile.TemporaryDirectory(prefix="gvoice-check-") as tmp:
        work = Path(tmp)
        stdin, stdout, stderr = work / "stdin.json", work / "stdout.json", work / "stderr.txt"
        stdin.write_text(json.dumps({"version": 1, "items": batch}, ensure_ascii=False), encoding="utf-8")
        with open(stdin, "rb") as sin, open(stdout, "wb") as sout, open(stderr, "wb") as serr:
            deadline = time.monotonic() + timeout_s
            try:
                proc = subprocess.Popen(argv, stdin=sin, stdout=sout, stderr=serr, start_new_session=True,
                                        pass_fds=machine_lock.held_fds())
            except FileNotFoundError:
                raise VerifierError("verifier.missing", path=argv[0])
            except OSError as exc:
                raise VerifierError("verifier.failed", message="cannot start %s: %s" % (argv[0], exc))
            try:
                while proc.poll() is None:
                    if should_cancel():
                        raise Cancelled()
                    if time.monotonic() >= deadline:
                        raise VerifierError("verifier.timeout", seconds="%g" % timeout_s)
                    if on_tick is not None:
                        on_tick(proc)
                    time.sleep(TICK_S)
            finally:
                if proc.poll() is None:
                    _kill_group(proc)
                else:  # the leader is gone; its children must not outlive it
                    _signal_group(proc, signal.SIGKILL)
        if proc.returncode != 0:
            raise VerifierError("verifier.failed", message="exit code %s: %s" % (
                proc.returncode, _tail(stderr) or "(no stderr)"))
        return _parse(stdout.read_bytes(), ids)
