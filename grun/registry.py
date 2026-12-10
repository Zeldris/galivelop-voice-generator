"""The registry: who is on the machine and who is waiting (D-23, docs/tasks/R12.3.md, DDD §9.2).

Informative only (invariant 17): the locks decide who holds a slot; nothing here is read to take one, and every
error while writing or removing a file is swallowed. Two kinds of files under ``<state>`` (`paths.state_dir`):

- ``apps/<app>-<pid>.json`` (``grun.app/0``, `schemas/grun.app.0.json`): one per process and application (Q-64),
  written by `registered`. The roles of one process (``server``, ``worker``, ``hold``) merge into its record, which
  is removed when the last one leaves. On registering, a process removes the dead records of its own application
  (Q-67); nobody else removes anything.
- ``waiting/<pid>-<resource>.json`` (``grun.wait/0``, `schemas/grun.wait.0.json`): a process waiting for a resource,
  written and removed by `machine_lock.hold` (`write_wait`, `remove_wait`). Two threads of one process waiting for
  the same resource share the file (accepted: it is information).

A record counts as alive (`alive`, Q-66) when ``kill(pid, 0)`` finds the process and its start time (field 22 of
``/proc/<pid>/stat``, clock ticks since boot) equals the stored ``pidStart``, so a reused pid is dead. Without
``/proc`` (or without ``pidStart``) only ``kill`` is asked. Tested on Linux only (SteamOS)."""
from __future__ import annotations

import contextlib
import datetime
import json
import os
import re
import stat
import threading
from pathlib import Path

from . import __version__, fsutil, paths

APP_SCHEMA = "grun.app/0"
WAIT_SCHEMA = "grun.wait/0"
ROLES = ("server", "worker", "hold")
# An application or resource name becomes part of a file name: no separator, no dot first, nothing odd.
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")

_lock = threading.Lock()
_active = {}  # app -> {"since": str, "entries": [[role, port, data], ...]} for the registrations of this process


def apps_dir() -> Path:
    """``<state>/apps``."""
    return paths.state_dir() / "apps"


def waiting_dir() -> Path:
    """``<state>/waiting``."""
    return paths.state_dir() / "waiting"


def safe_name(name) -> bool:
    """Can `name` be part of a registry file name (it cannot leave its folder nor hide as a dot file)?"""
    return isinstance(name, str) and NAME_RE.fullmatch(name) is not None


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pid_start(pid: int):
    """Start time of `pid` (field 22 of ``/proc/<pid>/stat``, clock ticks since boot), or ``None`` when it cannot be
    read (no ``/proc``, no such process). The process name (field 2) may hold spaces and parentheses: the fields
    are counted after its last ``)``."""
    try:
        with open("/proc/%d/stat" % pid, "rb") as f:
            text = f.read().decode("ascii", "replace")
        return int(text[text.rindex(")") + 2:].split()[19])
    except (OSError, ValueError, IndexError):
        return None


def alive(pid, start=None) -> bool:
    """Does the process `pid` that started at `start` (``pidStart``) still run? ``kill(pid, 0)`` (a
    ``PermissionError`` means it exists) and, when both `start` and ``/proc`` are there, the same start time."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid < 1:
        return False
    try:
        os.kill(pid, 0)
    except PermissionError:
        pass
    except (OSError, OverflowError, ValueError):  # a pid too big for the system call is no process
        return False
    if isinstance(start, bool) or not isinstance(start, int):
        return True
    current = pid_start(pid)
    return current is None or current == start


MAX_BYTES = 1024 * 1024  # a record is a few hundred bytes: anything bigger is not one


def _read(path: Path):
    """The JSON object in `path`, or ``None`` (missing, unreadable, not an object, not a regular file, bigger than
    `MAX_BYTES`). Opened without blocking, so a FIFO named ``*.json`` cannot hang the reader."""
    fd = None
    try:
        fd = os.open(str(path), os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0))
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        with os.fdopen(fd, "rb") as f:
            fd = None
            raw = f.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return None
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    finally:
        if fd is not None:
            os.close(fd)
    return data if isinstance(data, dict) else None


def _scan(folder: Path) -> list:
    """``[{"path", "record", "alive"}]`` for every ``*.json`` of `folder`, sorted by name; ``record`` is ``None`` (and
    ``alive`` false) when the file does not hold a JSON object. A pure read: creates nothing."""
    try:
        names = sorted(p for p in folder.iterdir() if p.name.endswith(".json") and not p.name.startswith("."))
    except OSError:
        return []
    out = []
    for path in names:
        record = _read(path)
        live = record is not None and alive(record.get("pid"), record.get("pidStart"))
        out.append({"path": str(path), "record": record, "alive": live})
    return out


def records() -> list:
    """The application records, alive and dead (see `_scan`)."""
    return _scan(apps_dir())


def waits() -> list:
    """The wait records, alive and dead (see `_scan`)."""
    return _scan(waiting_dir())


def _port(value):
    """`value` if it is a TCP port (an integer from 1 to 65535), else ``None``."""
    ok = isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 65535
    return value if ok else None


def findings() -> list:
    """What `grun status` and `grun doctor` warn about, one implementation for both: ``[{"code", "params"}]`` with
    ``code`` ``port_repeated`` (two live records of different processes with the same port) or ``dead_record`` (an
    application or wait record whose process is dead, or a file that is not a record). A pure read."""
    out, live = [], {}
    for kind, items in (("app", records()), ("wait", waits())):
        for item in items:
            record = item["record"]
            if not item["alive"]:
                out.append({"code": "dead_record", "params": {
                    "path": item["path"], "kind": kind if record is not None else "corrupt",
                    "app": (record or {}).get("app") or "?", "pid": (record or {}).get("pid", "?")}})
            elif kind == "app" and _port(record.get("port")) is not None:
                live.setdefault(record["port"], []).append(record)
    for port in sorted(live):
        pids = {r.get("pid") for r in live[port]}
        if len(pids) > 1:
            who = ", ".join("%s (pid %s)" % (r.get("app"), r.get("pid")) for r in live[port])
            out.append({"code": "port_repeated", "params": {"port": port, "apps": who}})
    return out


# -- applications ----------------------------------------------------------------------------------------------------

def _record_path(app: str) -> Path:
    return apps_dir() / ("%s-%d.json" % (app, os.getpid()))


def _write_record(app: str, state: dict) -> None:
    entries = state["entries"]
    port = next((e[1] for e in reversed(entries) if e[1] is not None), None)
    data = next((e[2] for e in reversed(entries) if e[2] is not None), None)
    record = {"schema": APP_SCHEMA, "app": app, "pid": os.getpid(), "pidStart": pid_start(os.getpid()),
              "roles": sorted({e[0] for e in entries}), "port": port, "data": data, "version": __version__,
              "since": state["since"]}
    fsutil.write_json(_record_path(app), record, mode=0o600)


def _clean_dead(app: str) -> None:
    """Remove the records of `app` whose process is dead (Q-67). The file is read again just before removing it, so a
    process that reused the pid and wrote its own record in between keeps it (except in a window of microseconds)."""
    me = os.getpid()
    for item in records():
        record = item["record"]
        if record is None or record.get("app") != app or item["alive"] or record.get("pid") == me:
            continue
        again = _read(Path(item["path"]))
        if again == record:
            with contextlib.suppress(OSError):
                os.unlink(item["path"])


@contextlib.contextmanager
def registered(app, role: str, *, port=None, data=None):
    """Register this process as `role` of `app` for the ``with`` block (port and data folder optional). The roles of
    one process merge into one record; the port and the folder are the latest given by a role still registered.
    Never raises because of the registry (invariant 17): a write that fails is ignored, and an `app` that is not a
    `safe_name` registers nothing. An unknown `role` is a programming error (``ValueError``)."""
    if role not in ROLES:
        raise ValueError("unknown role %r (one of %s)" % (role, ", ".join(ROLES)))
    if not safe_name(app):
        yield
        return
    entry = [role, port, None if data is None else str(data)]
    with _lock:
        state = _active.setdefault(app, {"since": _now(), "entries": []})
        first = not state["entries"]
        state["entries"].append(entry)
        with contextlib.suppress(Exception):
            if first:
                _clean_dead(app)
            _write_record(app, state)
    try:
        yield
    finally:
        with _lock:
            state = _active.get(app)
            if state is not None:
                with contextlib.suppress(ValueError):
                    state["entries"].remove(entry)
                with contextlib.suppress(Exception):
                    if state["entries"]:
                        _write_record(app, state)
                    else:
                        del _active[app]
                        os.unlink(str(_record_path(app)))


# -- waits -----------------------------------------------------------------------------------------------------------

def write_wait(resource: str, app=None, entry=None):
    """Write that this process waits for `resource`; the file's path, or ``None`` when it was not written."""
    if not safe_name(resource):
        return None
    pid = os.getpid()
    path = waiting_dir() / ("%d-%s.json" % (pid, resource))
    record = {"schema": WAIT_SCHEMA, "app": app, "pid": pid, "pidStart": pid_start(pid), "resource": resource,
              "entry": entry, "since": _now()}
    try:
        fsutil.write_json(path, record, mode=0o600)
    except Exception:
        return None
    return path


def remove_wait(path) -> None:
    """Remove a wait written by `write_wait` (``None`` does nothing). Errors are ignored."""
    if path is None:
        return
    with contextlib.suppress(OSError):
        os.unlink(str(path))
