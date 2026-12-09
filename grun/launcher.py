"""The optional launcher: start the worker when something is queued and none is alive (D-11).

Adapted from gimg@bc27219 gimg/service.py (`_Launcher`, `maybe_launch_worker`). It never imports an application: the
queue and the worker command come from outside. It never raises, so a failed launch cannot fail a request or stop the
service that calls it. The child it started and its backoff are kept per queue directory, shared by every `Launcher`
of this process. A started child is reaped by a daemon thread that waits on it (when the object has `wait`), so it
does not stay a zombie until the next call; `poll()` keeps returning its code."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import i18n

# a worker that exited with an error, or without consuming anything, is not relaunched sooner
RETRY_AFTER_FAILURE_S = 30.0


class _Child:
    """What this process knows about the worker of one queue."""

    def __init__(self):
        self.proc = None
        self.launched = frozenset()  # the ids that were runnable when `proc` was started
        self.not_before = 0.0


# Covers this process only: it serializes its threads and guards `_children`. Across processes nothing here stops two
# launches; the worker lock is what prevents two workers doing work.
_lock = threading.Lock()
_children: dict = {}  # resolved queue directory -> _Child


class Launcher:
    """`queue`: the application's `Queue` (it needs `queue.data`, and every entry of `list_runnable()` needs
    `entry["id"]`). `command`: the worker's argv. `log_path`: the file the worker's output is
    appended to. `popen` and `clock` are there for tests. `last_error`: the last failure reported, ``None`` again
    after a successful launch. `last_error` and the line on stderr carry the text of the exception (it can hold paths):
    it is for the operator and must not be passed to an API.

    `retry_after_s` and `clock` belong to each `Launcher` while the child is shared: the backoff is computed with the
    values of the `Launcher` that judges the child's exit, so use the same values in every one of a queue. The key
    (the resolved `queue.data`) is computed once in `__init__`: a symlink repointed afterwards leaves it stale."""

    def __init__(self, queue, command, *, log_path, lang=None, retry_after_s: float = RETRY_AFTER_FAILURE_S,
                 popen=subprocess.Popen, clock=time.monotonic):
        self.queue = queue
        self._key = Path(queue.data).resolve()  # once: a relative `data` and a later chdir must not split the child
        self.command = list(command)
        self.log_path = log_path
        self.lang = lang
        self.retry_after_s = retry_after_s
        self._popen = popen
        self._clock = clock
        self.last_error = None

    def maybe_launch(self) -> bool:
        """Start the worker if something runnable is queued, the queue is not paused and no worker is alive (the
        worker lock must be known to be free: unknown means do not start). A worker that exited with an error, or with
        code 0 leaving every entry that was runnable at its launch still runnable, delays the next launch by
        `retry_after_s`. The output goes to `log_path`, created with mode 0600 if missing (its folder is created with
        the default mode). Returns
        whether one was launched."""
        with _lock:
            try:
                # entries without a child whose backoff is over carry nothing: drop them (only this Launcher's
                # clock is used, so another Launcher with a different clock may see its entry dropped or kept)
                now = self._clock()
                for key in [k for k, c in _children.items()
                            if k != self._key and c.proc is None and now >= c.not_before]:
                    del _children[key]
                child = _children.setdefault(self._key, _Child())
                if child.proc is not None:
                    code = child.proc.poll()
                    if code is None:
                        return False  # ours is starting or running
                    # a pause before the worker claimed anything is not a failure of the worker
                    if code != 0 or (child.launched <= self._runnable_ids() and not self.queue.is_paused()):
                        child.not_before = self._clock() + self.retry_after_s
                    child.proc = None  # only once judged: if reading the queue failed, the next call judges it
                if self._clock() < child.not_before:
                    return False
                if self.queue.is_paused() or self.queue.worker_alive() is not False:
                    return False
                runnable = self._runnable_ids()
                if not runnable:
                    return False
                child.proc = self._start()
                child.launched = runnable
                self.last_error = None
                return True
            except Exception as exc:  # a failed launch must not fail a request or stop the service
                text = "%s: %s" % (type(exc).__name__, exc)
                if text != self.last_error:  # a periodic caller must not repeat one line for ever
                    self.last_error = text
                    try:
                        print(i18n.t("launcher.failed", self.lang, reason=text), file=sys.stderr, flush=True)
                    except Exception:
                        pass
                return False

    def _runnable_ids(self) -> frozenset:
        return frozenset(entry["id"] for entry in self.queue.list_runnable())

    def _start(self):
        """Run the command detached, its output appended to the log; the parent keeps no descriptor of it."""
        path = Path(self.log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            proc = self._popen(self.command, stdin=subprocess.DEVNULL, stdout=fd, stderr=subprocess.STDOUT,
                               start_new_session=True)
            if callable(getattr(proc, "wait", None)):
                threading.Thread(target=proc.wait, daemon=True).start()  # reaps it when it exits
            return proc
        finally:
            os.close(fd)
