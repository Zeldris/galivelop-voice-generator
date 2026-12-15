"""Atomic write of bytes, the one implementation of gvoice.

Here and not in `grun.fsutil`, which is vendored as it is (R3); it does for bytes what `grun.fsutil.write_json` does
for a document."""
from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path

from grun import fsutil

from . import outputs


def write_bytes(path, data: bytes) -> None:
    """Write `data` via a temp file in the same folder (``outputs.TEMP_PREFIX``/``TEMP_SUFFIX``, which the sweeps of the
    worker know) + `os.replace`: the file is whole or absent. The temp file is synced before the rename and the folder
    after it, so a power cut cannot leave the name pointing at nothing. The mode is the one a plain open() gives."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(out.parent), prefix=outputs.TEMP_PREFIX + out.name + ".",
                               suffix=outputs.TEMP_SUFFIX)
    try:
        fsutil.honour_umask(fd)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, out)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    fsutil._fsync_dir(out.parent)
