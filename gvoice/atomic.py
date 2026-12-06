"""One atomic byte writer for `gvoice` (`grun.fsutil` is vendored as it is, so this lives here)."""

from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path

from grun import fsutil


def write_bytes(path, data: bytes) -> None:
    """Write bytes via temp file + `os.replace` (the file is whole or absent), then make the rename durable."""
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
    fsutil._fsync_dir(path.parent)
