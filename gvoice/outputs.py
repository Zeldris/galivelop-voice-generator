"""Atomic output of the files an external process or a library writes by path.

Here and not in `grun.fsutil`, which is vendored as it is (R3)."""
from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path

from grun import fsutil

TEMP_PREFIX = "."  # a temporary is ``.<name>.<random>.tmp`` in the folder of the file it will replace
TEMP_SUFFIX = ".tmp"


@contextlib.contextmanager
def atomic_output(path):
    """Yields the path of an unguessable temp file, created exclusively in the same directory as `path`; on a clean
    exit it is synced and replaces `path` (os.replace); on any error it is removed and `path` stays as it was. `path`
    must not be a symlink (resolve it first: os.replace would swap it)."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=TEMP_PREFIX + path.name + ".", suffix=TEMP_SUFFIX)
    try:
        fsutil.honour_umask(fd)
        os.close(fd)
        yield Path(tmp)
        with open(tmp, "rb") as fh:
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
