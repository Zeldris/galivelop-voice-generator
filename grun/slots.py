"""Slots: every resource of the machine has N of them, taken in a fixed order (D-19..D-21, docs/tasks/R12.4.md).

- **Capacities** (`capacities`): ``gpu`` 1 and ``cpu`` 1 by default; ``<state>/resources.json`` (``grun.resources/0``,
  `schemas/grun.resources.0.json`, `paths.resources_path`) adds resources or changes capacities (an integer from 1
  to `MAX_CAPACITY`; ``gpu`` only 1). The person writes it, `grun` never does. It is read without blocking, only if
  it is a regular file of at most `MAX_RESOURCES_BYTES`; anything invalid in it is ``machine.bad_resources`` and
  nothing is taken. Unknown fields are ignored.
- **Slots:** ``gpu`` is ``gpu.lock``, taken with `machine_lock.hold` unchanged (its holder stays ``grun.lock/1``,
  invariant 6). Any other resource has ``<state>/slots/<resource>/<i>.lock``, ``i`` from 0 to N-1, never deleted nor
  replaced (invariant 5). Taking one tries every slot with ``LOCK_EX | LOCK_NB``; when none is free the process
  writes a wait record (`registry.write_wait`) and polls, cancellable (`machine_lock.WaitCancelled`), as
  `machine_lock` does. The holder record ``grun.slot/1`` (`schemas/grun.slot.1.json`) is written in place into the
  slot and emptied before letting go; it is informative only (invariant 17). The capacity is read when the request
  starts: lowering it while there are holders may leave, for a while, more holders than the new figure (Q-75).
- **Fixed order** (D-21, Q-74): ``gpu``, ``cpu``, then the person's resources in alphabetical order. `hold` takes the
  ones it is given in that order whatever the order of the call, releases them in reverse, and takes a repeated one
  once. Reentrant per thread and resource. A thread that holds a resource taken here and asks for an earlier one gets
  ``machine.bad_order`` instead of risking a deadlock; between nested processes (``grun hold cpu -- grun hold gpu``)
  this cannot be seen.

The reads (`capacities`, `known`, `busy`, `probe`, `holder`, `slots_status`, `over_capacity`) create nothing
(D-15). Tested on Linux only (SteamOS)."""
from __future__ import annotations

import contextlib
import datetime
import fcntl
import json
import os
import re
import stat
import threading
import time

from . import machine_lock, paths, registry
from .errors import GrunError

POLL_S = machine_lock.POLL_S
WaitCancelled = machine_lock.WaitCancelled
SLOT_SCHEMA = "grun.slot/1"
RESOURCES_SCHEMA = "grun.resources/0"
DEFAULTS = {"gpu": 1, "cpu": 1}
BUILTIN = ("gpu", "cpu")  # the head of the fixed order; the rest go alphabetically after them
MAX_CAPACITY = 64
MAX_RESOURCES_BYTES = 64 * 1024
MAX_HOLDER_BYTES = 64 * 1024
MAX_PID = 2 ** 31 - 1
MAX_TEXT = 1000  # longest app or entry accepted in a holder record
SINCE_RE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
_OPEN_FLAGS = os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_NOFOLLOW", 0)

_lock = threading.Lock()
_fds = []  # descriptors of the slots (not gpu) this process holds right now (see `held_fds`)
_tls = threading.local()  # .held: the resources this thread holds through `hold`, in the order taken; .fds: their
#                           slot descriptors (not gpu)


# -- capacities ------------------------------------------------------------------------------------------------------

def _bad(field: str):
    return GrunError("machine.bad_resources", path=str(paths.resources_path()), field=field)


def _no_duplicates(pairs):
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate key")
    return dict(pairs)


def _field(name) -> str:
    """``capacity.<name>``, with a name that is not a `registry.safe_name` written escaped (it may hold a NUL)."""
    return "capacity." + (name if registry.safe_name(name) else json.dumps(name, ensure_ascii=True))


def capacities() -> dict:
    """``{resource: capacity}``: the defaults with ``resources.json`` on top. No file means the defaults; anything
    else that is not a valid ``grun.resources/0`` raises ``machine.bad_resources`` (``path``, ``field``). Creates
    nothing."""
    path = paths.resources_path()
    fd = None
    try:
        try:
            fd = os.open(str(path), os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0))
        except (FileNotFoundError, NotADirectoryError):  # no file (or no state folder where one is expected)
            return dict(DEFAULTS)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise _bad("file")
        with os.fdopen(fd, "rb") as f:
            fd = None
            raw = f.read(MAX_RESOURCES_BYTES + 1)
    except OSError:
        raise _bad("file")
    finally:
        if fd is not None:
            os.close(fd)
    if len(raw) > MAX_RESOURCES_BYTES:
        raise _bad("file")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicates)
    except (ValueError, RecursionError):  # UnicodeDecodeError and too many digits are ValueErrors
        raise _bad("json")
    if not isinstance(data, dict):
        raise _bad("json")
    if data.get("schema") != RESOURCES_SCHEMA:
        raise _bad("schema")
    given = data.get("capacity")
    if not isinstance(given, dict):
        raise _bad("capacity")
    out = dict(DEFAULTS)
    for name, value in given.items():
        if not registry.safe_name(name):
            raise _bad(_field(name))
        top = 1 if name == "gpu" else MAX_CAPACITY
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= top:
            raise _bad(_field(name))
        out[name] = value
    return out


def _order_key(name: str):
    return (BUILTIN.index(name), "") if name in BUILTIN else (len(BUILTIN), name)


def ordered(names) -> list:
    """`names` without repeats, in the fixed order (D-21): ``gpu``, ``cpu``, then the rest alphabetically."""
    return sorted(set(names), key=_order_key)


def known() -> list:
    """``[(resource, capacity)]`` of every known resource, in the fixed order. Raises ``machine.bad_resources``."""
    caps = capacities()
    return [(name, caps[name]) for name in ordered(caps)]


# -- taking ----------------------------------------------------------------------------------------------------------

def _held() -> list:
    held = getattr(_tls, "held", None)
    if held is None:
        held = _tls.held = []
    return held


def held() -> list:
    """The resources this thread holds through `hold`, in the order it took them."""
    return list(_held())


def held_fds() -> tuple:
    """The descriptors of every slot this process holds now, ``gpu`` (`machine_lock.held_fds`) included. A child that
    gets them (``pass_fds``, or inheritable) keeps the slots while it lives, even if this process dies."""
    with _lock:
        return tuple(machine_lock.held_fds()) + tuple(_fds)


def _thread_fds() -> list:
    fds = getattr(_tls, "fds", None)
    if fds is None:
        fds = _tls.fds = []
    return fds


def thread_fds() -> tuple:
    """The descriptors of the slots held by this thread only: ``gpu`` when this thread owns the machine lock (through
    `hold` or `machine_lock.hold`) and the slots it took through `hold`. What a child started by this thread must
    inherit: `held_fds` also gives those of other threads, which a child would keep after they let go."""
    gpu = tuple(machine_lock.held_fds()) if machine_lock._owner == threading.get_ident() else ()
    return gpu + tuple(_thread_fds())


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_holder(fd: int, resource: str, slot: int, app, entry) -> None:
    """The ``grun.slot/1`` record, in place through the locked descriptor. Best effort: the slot does not depend on it."""
    record = {"schema": SLOT_SCHEMA, "app": app, "pid": os.getpid(), "entry": entry, "since": _now(),
              "resource": resource, "slot": slot}
    try:
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, json.dumps(record).encode("utf-8"))
    except (OSError, ValueError, TypeError):
        pass


def _open_slots(resource: str, capacity: int) -> list:
    """Open (creating them when missing) the `capacity` slot files of `resource`: ``[(index, fd)]``. Without blocking
    (a FIFO cannot hang it) nor following a link; anything that is not a regular file is ``slots.unavailable``."""
    opened = []
    try:
        for index in range(capacity):
            path = paths.slot_path(resource, index)
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(str(path), os.O_RDWR | os.O_CREAT | _OPEN_FLAGS, 0o600)
            except OSError as exc:
                raise GrunError("slots.unavailable", path=str(path), reason=exc.strerror or str(exc))
            opened.append((index, fd))
            try:
                regular = stat.S_ISREG(os.fstat(fd).st_mode)
            except OSError as exc:
                raise GrunError("slots.unavailable", path=str(path), reason=exc.strerror or str(exc))
            if not regular:
                raise GrunError("slots.unavailable", path=str(path), reason="not a regular file")
    except BaseException:
        for _, fd in opened:
            os.close(fd)
        raise
    return opened


@contextlib.contextmanager
def _hold_slot(resource, capacity, should_cancel, on_wait, poll_s, app, entry):
    """One slot of `resource` (not ``gpu``) for the ``with`` block."""
    opened = _open_slots(resource, capacity)
    taken = None  # (index, fd) once held
    waiting = None  # the wait record, while there is one
    try:
        waited = False
        while taken is None:
            for index, fd in opened:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                except OSError as exc:
                    raise GrunError("slots.lock_failed", path=str(paths.slot_path(resource, index)),
                                    reason=exc.strerror or str(exc))
                taken = (index, fd)
                break
            if taken is not None:
                break
            if not waited:
                waited = True
                waiting = registry.write_wait(resource, app, entry)
                if on_wait is not None:
                    on_wait(resource)
            if should_cancel is not None and should_cancel():
                raise WaitCancelled()
            time.sleep(poll_s)
        registry.remove_wait(waiting)
        waiting = None
        for item in [i for i in opened if i != taken]:  # the free slots it did not take: closing them releases nothing
            opened.remove(item)  # before closing: a signal here must not make the `finally` close a reused number
            os.close(item[1])
        with _lock:
            _fds.append(taken[1])
        _thread_fds().append(taken[1])
        _write_holder(taken[1], resource, taken[0], app, entry)
        yield taken[0]
    finally:
        registry.remove_wait(waiting)
        if taken is not None:
            with _lock:
                if taken[1] in _fds:
                    _fds.remove(taken[1])
            if taken[1] in _thread_fds():
                _thread_fds().remove(taken[1])
            try:
                os.ftruncate(taken[1], 0)  # still locked here: clear the record before letting go
            except OSError:
                pass
        for _, fd in opened:
            os.close(fd)  # closing releases the slot


@contextlib.contextmanager
def _hold_gpu(should_cancel, on_wait, poll_s, app, entry):
    wait = None if on_wait is None else (lambda: on_wait("gpu"))
    with machine_lock.hold(should_cancel, wait, poll_s, app=app, entry=entry):
        yield 0


@contextlib.contextmanager
def _track(resource):
    held = _held()
    held.append(resource)
    try:
        yield
    finally:
        held.remove(resource)


@contextlib.contextmanager
def hold(resources, should_cancel=None, on_wait=None, poll_s: float = POLL_S, *, app=None, entry=None):
    """Hold one slot of each of `resources` (a name or a list of names) for the ``with`` block: taken in the fixed
    order (`ordered`) and released in reverse; a repeated name counts once. `on_wait(resource)` is called once per
    resource that turns out to be busy; `should_cancel` is asked while waiting (true raises `WaitCancelled`, and the
    ones already taken are released). `app` and `entry` go into the holder records and wait records.

    Before taking anything: ``machine.bad_resources`` (broken ``resources.json``), ``machine.unknown_resource`` and
    ``machine.bad_order`` (this thread holds, through `hold`, a resource that goes after one it asks for and does not
    hold). A resource this thread already holds is not taken again (reentrant; nested calls ignore `app` and
    `entry` for it). Opening a slot fails with ``machine_lock.unavailable`` (``gpu``) or ``slots.unavailable``, and a
    ``flock`` that fails for another reason than "busy" with ``slots.lock_failed``; the ones already taken are
    released. An exception inside the block releases everything."""
    names = [resources] if isinstance(resources, str) else list(resources)
    caps = capacities()
    for name in names:
        if not isinstance(name, str) or name not in caps:
            raise GrunError("machine.unknown_resource", resource=str(name), known=", ".join(ordered(caps)))
    if not names:
        raise GrunError("machine.unknown_resource", resource="", known=", ".join(ordered(caps)))
    mine = _held()
    wanted = [name for name in ordered(names) if name not in mine]
    if wanted and mine:
        last = max(mine, key=_order_key)
        if _order_key(wanted[0]) < _order_key(last):
            raise GrunError("machine.bad_order", resource=wanted[0], held=last)
    with contextlib.ExitStack() as stack:
        for name in wanted:
            if name == "gpu":
                try:
                    stack.enter_context(_hold_gpu(should_cancel, on_wait, poll_s, app, entry))
                except OSError as exc:  # machine_lock lets a flock that fails for another reason through
                    raise GrunError("slots.lock_failed", path=str(paths.machine_lock_path()),
                                    reason=exc.strerror or str(exc))
            else:
                stack.enter_context(_hold_slot(name, caps[name], should_cancel, on_wait, poll_s, app, entry))
            stack.enter_context(_track(name))
        yield


# -- reads -----------------------------------------------------------------------------------------------------------

def busy(resource: str, index: int):
    """Does someone hold slot `index` of `resource`? ``True`` / ``False``, or ``None`` when it cannot be known (not a
    regular file, cannot be opened, ``flock`` fails for another reason). No file means free. Creates nothing."""
    if resource == "gpu":
        return machine_lock.busy() if index == 0 else False
    if not registry.safe_name(resource):
        return None
    try:
        fd = os.open(str(paths.slot_path(resource, index)), os.O_RDONLY | _OPEN_FLAGS)
    except FileNotFoundError:
        return False
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        except OSError:
            return None
        return False
    finally:
        os.close(fd)


def _text(value, *, allow_int=False) -> bool:
    if value is None:
        return True
    if allow_int and isinstance(value, int) and not isinstance(value, bool):
        return -MAX_PID <= value <= MAX_PID
    return (isinstance(value, str) and len(value) <= MAX_TEXT
            and not any(ord(c) < 0x20 or ord(c) == 0x7F or 0xD800 <= ord(c) <= 0xDFFF for c in value))


def _valid_record(data, resource: str, index: int) -> dict:
    """The known fields of `data` if it is the ``grun.slot/1`` record of that slot, else ``{}``."""
    if not isinstance(data, dict) or data.get("schema") != SLOT_SCHEMA:
        return {}
    pid, slot, since = data.get("pid"), data.get("slot"), data.get("since")
    ok = (isinstance(pid, int) and not isinstance(pid, bool) and 1 <= pid <= MAX_PID
          and isinstance(slot, int) and not isinstance(slot, bool) and slot == index
          and data.get("resource") == resource
          and isinstance(since, str) and SINCE_RE.fullmatch(since) is not None
          and _text(data.get("app")) and _text(data.get("entry"), allow_int=True))
    if not ok:
        return {}
    return {k: data.get(k) for k in ("schema", "app", "pid", "entry", "since", "resource", "slot")}


def _read_slot(resource: str, index: int):
    """The JSON value in the slot file, or ``None``: not a regular file, bigger than `MAX_HOLDER_BYTES`, not JSON."""
    fd = None
    try:
        fd = os.open(str(paths.slot_path(resource, index)), os.O_RDONLY | _OPEN_FLAGS)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        with os.fdopen(fd, "rb") as f:
            fd = None
            raw = f.read(MAX_HOLDER_BYTES + 1)
        if len(raw) > MAX_HOLDER_BYTES:
            return None
        return json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    finally:
        if fd is not None:
            os.close(fd)


def probe(resource: str, index: int) -> tuple:
    """``(busy, holder)`` of slot `index` of `resource`, consistent with each other: `busy` as in `busy`; `holder`
    ``None`` unless `busy` is ``True``, then the holder record (for ``gpu`` `machine_lock.holder`, ``grun.lock/1``;
    for the rest the ``grun.slot/1`` record with its known fields only) or ``{}`` when there is no valid one. The
    slot is probed once and, when it reads busy without a record (released between the probe and the read, or
    taken and not yet written), once more. Creates nothing."""
    if resource == "gpu":
        if index != 0:
            return False, None
        state = machine_lock.busy()
        record = machine_lock.holder() if state else None
        if state and record is None:  # `holder` probes again: the lock changed in between
            state = machine_lock.busy()
            record = (machine_lock.holder() or {}) if state else None
        return state, record
    state = busy(resource, index)
    if state is not True:
        return state, None
    record = _valid_record(_read_slot(resource, index), resource, index)
    if not record:
        state = busy(resource, index)
        record = _valid_record(_read_slot(resource, index), resource, index) if state is True else None
    return state, record


def holder(resource: str, index: int):
    """``None`` if nobody holds slot `index` of `resource` (or `busy` cannot tell); else its holder record, or ``{}``
    when the file does not hold a valid one (see `probe`). Creates nothing."""
    return probe(resource, index)[1]


def slots_status(resource: str, capacity: int) -> list:
    """``[{"slot", "busy", "holder"}]`` for each of the `capacity` slots of `resource`, from `probe`. A pure read."""
    return [dict(zip(("slot", "busy", "holder"), (i,) + probe(resource, i))) for i in range(capacity)]


def over_capacity(resource: str, capacity: int) -> list:
    """The slots of `resource` (not ``gpu``) at or above `capacity` that are still held, as `slots_status` gives them
    (Q-75, Q-77): a holder that took one before the capacity was lowered keeps it until it lets go. Only the names
    ``<i>.lock`` with ``capacity <= i < MAX_CAPACITY`` are looked at (no higher one can ever be taken), one by one
    and without reading the folder, so no other name (``01.lock``, ``x.lock``, a huge index) and no number of
    entries can make it longer. A free one is left out. Only regular files (`os.lstat`, without following a link)
    are probed: a link, FIFO or folder up there cannot be held through `hold` and is left out without opening it;
    a regular one that cannot be probed (`busy` ``None``) is listed as unknown, like a normal slot. A missing,
    non-folder or unreadable ``slots/<resource>`` lists nothing. A pure read: creates nothing."""
    if resource == "gpu" or not registry.safe_name(resource):
        return []
    out = []
    for index in range(max(capacity, 0), MAX_CAPACITY):
        try:
            regular = stat.S_ISREG(os.lstat(str(paths.slot_path(resource, index))).st_mode)
        except OSError:  # missing (free), or the folder is missing, not a folder or cannot be searched
            continue
        if not regular:
            continue
        state, record = probe(resource, index)
        if state is not False:
            out.append({"slot": index, "busy": state, "holder": record})
    return out
