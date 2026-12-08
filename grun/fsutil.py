"""Atomic JSON files and per-file locks.

Extracted from gvoice@8a17618 gvoice/fsutil.py."""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import tempfile
from pathlib import Path

from .errors import GrunError

_MISSING = object()


def _read_umask_once() -> int:
    mask = os.umask(0o022)
    os.umask(mask)
    return mask


_IMPORT_UMASK = _read_umask_once()  # the only time this module changes the umask: at import, before any thread uses it


def current_umask() -> int:
    """The process umask without changing it: ``Umask:`` of ``/proc/self/status`` (Linux), else the one read once
    when this module was imported (changing it on every call would let other threads create 0666 files)."""
    try:
        with open("/proc/self/status", encoding="ascii", errors="replace") as fh:
            for row in fh:
                if row.startswith("Umask:"):
                    return int(row.split()[1], 8)
    except (OSError, ValueError, IndexError):
        pass
    return _IMPORT_UMASK


def honour_umask(fd: int) -> None:
    """`mkstemp` files are 0600; give the final file the mode a plain open() would (0666 & ~umask)."""
    os.fchmod(fd, 0o666 & ~current_umask())


def _fsync_dir(folder: Path) -> None:
    """Make a rename in `folder` durable; a platform that cannot open a folder (Windows) is skipped."""
    try:
        fd = os.open(str(folder), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def write_json(path, data, mode=None) -> None:
    """Write JSON (indent 2, sorted keys, trailing newline) via temp file + os.replace. `mode` is the file's
    permission bits (e.g. ``0o600``), set on the temp file before the rename so there is no window with another mode;
    ``None`` gives the mode a plain open() would (`honour_umask`)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".", suffix=".tmp")
    try:
        fh = os.fdopen(fd, "w", encoding="utf-8")
    except BaseException:
        os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    try:
        with fh:
            if mode is None:
                honour_umask(fh.fileno())
            else:
                os.fchmod(fh.fileno(), mode)
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    _fsync_dir(path.parent)


def read_json(path, default=_MISSING):
    """Read JSON; if the file is missing return `default` (or raise FileNotFoundError)."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        if default is _MISSING:
            raise
        return default


def read_json_as(file, code, default=_MISSING, **params):
    """`read_json` whose unreadable or invalid content (OSError, ValueError, a JSON nested too deep) raises
    `GrunError(code, **params)`; a missing file is still `default` (or FileNotFoundError)."""
    try:
        return read_json(file, default)
    except FileNotFoundError:
        raise
    except (OSError, ValueError, RecursionError):
        raise GrunError(code, **params) from None


@contextlib.contextmanager
def lock(path):
    """Exclusive flock on `<path>.lock` for a read-modify-write of `path`."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + ".lock")
    fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)  # closing releases the lock


@contextlib.contextmanager
def try_lock(path):
    """Like `lock` but without waiting: yields ``True`` with the lock taken, ``False`` if another process holds it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path.with_name(path.name + ".lock")), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            taken = True
        except BlockingIOError:
            taken = False
        yield taken
    finally:
        os.close(fd)


def held(path):
    """Does a process hold `path` (a lock file itself, not ``<path>.lock``) right now? ``True`` / ``False``, or
    ``None`` when it cannot be known (the file exists but cannot be opened, or ``flock`` fails for a reason other
    than the lock being taken). A pure read: it creates nothing, and no
    file means no holder. The probe takes the lock *shared*, so two probes at the same moment never see each other
    as the holder. Adapted from gimg@HEAD gimg/fsutil.py."""
    try:
        fd = os.open(str(path), os.O_RDWR)
    except FileNotFoundError:
        return False
    except OSError:
        return None
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        except OSError:  # e.g. ENOLCK: the lock could not be tried, so nobody can tell
            return None
        return False
    finally:
        os.close(fd)  # closing releases the lock
