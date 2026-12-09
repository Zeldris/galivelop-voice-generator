"""``grun hold <resource>[,<resource>...] [--app A] [--timeout S] [--evict-ollama] -- <order> [args...]`` (D-22,
docs/tasks/R12.2.md, docs/tasks/R12.4.md).

The door to the machine's resources for everything that does not vendor `grun` (shell, cargo, TypeScript, Rust): it
takes one slot of each resource of the list (`slots.hold`: the fixed order whatever the order of the call, a repeated
one once; `gpu` is the machine lock, holder record with `app`), optionally unloads Ollama (D-7, only with `gpu` in the
list), runs the order as a child that inherits the descriptors of every slot (invariant 3) with the same stdin, stdout and stderr, and returns the order's exit code
(invariant 18). `--timeout` is one budget for taking every resource; when it expires or a signal arrives, the ones
already taken are released. Its own codes, only when the order was not run: `EXIT_TIMEOUT`, `EXIT_GRUN`, `EXIT_NOEXEC`,
`EXIT_NOTFOUND`, and 128+N when signal N cancelled the wait. An order killed by signal N gives 128+N too, as in a
shell; the message on stderr tells the two apart. Messages go to stderr only: stdout belongs to the order.

Signals (`FORWARD`) stay blocked in this process and are taken with `sigtimedwait` (Linux). While waiting or
unloading they cancel; while the order runs they are forwarded to it, except those the kernel generated (Ctrl-C,
Ctrl-\\, a terminal hangup: ``si_code == SI_KERNEL``), which already reached the order because it is in the same
process group. A signal sent to the whole group (``killpg``, ``kill %1``, ``timeout``) therefore reaches the order
twice: directly and forwarded (docs/tasks/R12.2.md, Q-55). The order starts with the signal mask grun hold started
with. If this process is killed with SIGKILL, the order keeps running and keeps its slots. As a command (`cli`), when a
signal of `FORWARD` killed the order or cancelled the wait, grun hold dies by the same signal after releasing its
slots."""
from __future__ import annotations

import argparse
import contextlib
import math
import os
import signal
import subprocess
import sys
import time

from . import i18n, machine_lock, ollama, paths, registry, slots
from .errors import GrunError

EXIT_TIMEOUT = 75  # the same as the `flock -E 75` recipe of grun.lock/1
EXIT_GRUN = 125  # grun failed: bad usage, unknown resource, bad resources.json, slot unavailable, Ollama that keeps them
EXIT_NOEXEC = 126  # the order exists but cannot be executed
EXIT_NOTFOUND = 127  # the order is not found
FORWARD = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)
SI_KERNEL = 0x80  # Linux: a signal the kernel generated (from the terminal), not sent by a process
EVICT_WAIT_S = 15.0


class _Usage(Exception):
    """Bad command line; the message says why."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Usage(message)


def _say(key, lang, **params) -> None:
    try:
        print("grun hold: " + i18n.t(key, lang, **params), file=sys.stderr, flush=True)
    except Exception:  # a closed stderr must not change the exit code
        pass


def _parse(argv, lang):
    """(args, order) or `_Usage`. Everything after the first ``--`` is the order, untouched."""
    if "--" not in argv:
        raise _Usage(i18n.t("hold.no_order", lang))
    cut = argv.index("--")
    own, order = argv[:cut], argv[cut + 1:]
    if not order:
        raise _Usage(i18n.t("hold.no_order", lang))
    parser = _Parser(prog="grun hold", add_help=False)
    parser.add_argument("resources")
    parser.add_argument("--app")
    parser.add_argument("--timeout")
    parser.add_argument("--evict-ollama", action="store_true")
    parser.add_argument("--lang")
    args = parser.parse_args(own)
    # Names separated by commas: an empty item (``gpu,``, ``,``) or one with blanks is a usage error, not skipped.
    names = args.resources.split(",")
    if any(not n or n != "".join(n.split()) for n in names):
        raise _Usage(i18n.t("error.hold.bad_list", lang, resources=args.resources))
    if args.evict_ollama and "gpu" not in names:
        raise _Usage(i18n.t("error.hold.evict_without_gpu", lang))
    args.names = names
    if args.timeout is not None:
        try:
            # float() reads a decimal point whatever the locale; a comma is refused
            value = float(args.timeout) if all(c in "0123456789.+-eE" for c in args.timeout) else None
        except ValueError:
            value = None
        if value is None or not math.isfinite(value) or value < 0:
            raise _Usage(i18n.t("error.hold.bad_timeout", lang, value=args.timeout))
        args.timeout, args.timeout_text = value, args.timeout
    return args, order


def _one_holder(record, lang) -> str:
    if not record:
        return i18n.t("hold.holder_unknown", lang)
    if record.get("app") is None:  # a holder without --app (or flock(1) with a record of its own)
        return i18n.t("hold.holder_no_app", lang, pid=record.get("pid"))
    return i18n.t("hold.holder", lang, app=record.get("app"), pid=record.get("pid"))


def _holder_text(resource, capacity, lang) -> str:
    """Who holds `resource`: the holder of ``gpu``, or those of every busy slot of another one, separated by "; "."""
    if resource == "gpu":
        return _one_holder(machine_lock.holder(), lang)
    records = [slots.holder(resource, i) for i in range(capacity)]
    texts = [_one_holder(r, lang) for r in records if r is not None]
    return "; ".join(texts) if texts else i18n.t("hold.holder_unknown", lang)


class _Signals:
    """The signals of `FORWARD`, blocked and taken by polling. `got` is the first one that cancelled a wait."""

    def __init__(self):
        self.got = None

    def poll(self, timeout: float = 0.0):
        """The siginfo of a pending signal of `FORWARD` or SIGCHLD, waiting up to `timeout` s; else ``None``."""
        return signal.sigtimedwait(FORWARD + (signal.SIGCHLD,), timeout)

    def cancelled(self) -> bool:
        """Has a signal of `FORWARD` arrived (it cancels a wait)? SIGCHLD is not a cancel: nothing runs yet."""
        while self.got is None:
            info = self.poll()
            if info is None:
                return False
            if info.si_signo != signal.SIGCHLD:
                self.got = info.si_signo
        return True


@contextlib.contextmanager
def _blocked():
    """`FORWARD` and SIGCHLD blocked for the block, which gets the mask from before and a list. Before the mask is
    restored, the signals of `FORWARD` still pending (arrived after the last `sigtimedwait`) are taken and their
    siginfo appended to that list, so they are neither delivered on restore nor lost. A pending SIGCHLD is left for
    the restored mask (a caller in the same process may have its own handler)."""
    old = signal.pthread_sigmask(signal.SIG_BLOCK, FORWARD + (signal.SIGCHLD,))
    late = []
    try:
        yield old, late
    finally:
        try:
            while True:
                info = signal.sigtimedwait(FORWARD, 0)
                if info is None:
                    break
                late.append(info)
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, old)


def _run(order, sigs: _Signals, mask, lang):
    """Start the order with the slot descriptors of this thread (`slots.thread_fds`: never those another thread of
    the process holds, which the order would keep after that thread lets go) and the signal `mask` grun hold started
    with (set in the child between fork and exec), forward the signals a process sent us; (its code, the signal of
    `FORWARD` that killed it or ``None``, whether it was started). As ``flock(1)``, the order also gets every descriptor grun hold inherited
    (``cat <(...)``, the jobserver of ``make -j``, ``LISTEN_FDS``, ``3>file``): the slot ones are made inheritable and
    nothing is closed (``pass_fds`` would force ``close_fds``). Python's own descriptors are not inheritable
    (PEP 446). The slot descriptors get back their inheritable flag once the order started: ``slots.hold`` is
    reentrant, and one of a caller in this process must not leak into its later children."""
    was = {fd: os.get_inheritable(fd) for fd in slots.thread_fds()}
    try:
        for fd in was:
            os.set_inheritable(fd, True)
        try:
            child = subprocess.Popen(order, close_fds=False,
                                     preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_SETMASK, mask))
        finally:
            for fd, inheritable in was.items():
                os.set_inheritable(fd, inheritable)
    except FileNotFoundError:
        _say("hold.not_found", lang, order=order[0])
        return EXIT_NOTFOUND, None, False
    except OSError as exc:  # EACCES, ENOEXEC, a folder...
        _say("hold.not_executable", lang, order=order[0], reason=exc.strerror or str(exc))
        return EXIT_NOEXEC, None, False
    while True:
        code = child.poll()
        if code is not None:
            if code < 0:
                return 128 - code, (-code if -code in FORWARD else None), True
            return code, None, True
        info = sigs.poll(1.0)  # SIGCHLD wakes it as soon as the order exits
        if info is not None and info.si_signo != signal.SIGCHLD and info.si_code != SI_KERNEL:
            try:
                child.send_signal(info.si_signo)
            except OSError:
                pass


def main(argv=None) -> int:
    """``grun hold ...`` called from Python: the exit code of the order, or one of grun's when it was not run. A
    signal that killed the order or cancelled the wait gives 128+N here; `cli` dies by it instead."""
    return _main(argv)[0]


def cli(argv=None) -> int:
    """``python -m grun hold ...``: as `main`, but when signal N killed the order or cancelled the wait, grun hold dies
    by N too (with the lock already released), as GNU ``timeout`` does, so the shell sees 128+N *and* the death by a
    signal: a bash loop stops on Ctrl-C instead of taking it as handled by the order."""
    code, sig = _main(argv)
    if sig is not None:
        _die_by(sig)
    return code


def _die_by(sig) -> None:
    """Kill this process with `sig`: default action, no core file (SIGQUIT), the signal unblocked. Returns only if
    it did not die (it cannot happen with a default action that terminates)."""
    with contextlib.suppress(Exception):
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, resource.getrlimit(resource.RLIMIT_CORE)[1]))
    with contextlib.suppress(Exception):
        sys.stdout.flush()
        sys.stderr.flush()
    signal.signal(sig, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, (sig,))
    os.kill(os.getpid(), sig)


def _main(argv):
    """(exit code, signal to die by or ``None``)."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv in (["-h"], ["--help"]):
        print(i18n.t("hold.help", None))
        return 0, None
    try:
        args, order = _parse(argv, None)
    except _Usage as exc:
        _say("hold.usage", None, reason=str(exc))
        return EXIT_GRUN, None
    lang = i18n.normalise(args.lang) if args.lang else None
    if not hasattr(signal, "sigtimedwait"):  # macOS: grun hold is tested on Linux only
        _say("hold.failed", lang, message=GrunError("hold.no_sigtimedwait").message(lang))
        return EXIT_GRUN, None
    # An inherited SIG_IGN for SIGCHLD makes the kernel reap the order: Popen.poll() would see ECHILD and give 0.
    old_chld = signal.getsignal(signal.SIGCHLD)
    if old_chld == signal.SIG_IGN:
        signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    try:
        # Before taking anything: a broken resources.json is grun's failure; an unknown resource, bad usage.
        try:
            caps = slots.capacities()
        except GrunError as exc:
            _say("hold.failed", lang, message=exc.message(lang))
            return EXIT_GRUN, None
        unknown = [n for n in args.names if n not in caps]
        if unknown:
            reason = i18n.t("error.hold.unknown_resource", lang, resource=unknown[0],
                            known=", ".join(slots.ordered(caps)))
            _say("hold.usage", lang, reason=reason)
            return EXIT_GRUN, None
        return _hold(args, order, caps, lang)
    finally:
        if old_chld == signal.SIG_IGN:
            signal.signal(signal.SIGCHLD, old_chld)


def _hold(args, order, caps, lang):
    sigs = _Signals()
    # One deadline for taking every resource of the list (`slots.hold` asks the same `should_cancel` for each).
    deadline = None if args.timeout is None else time.monotonic() + args.timeout
    taken = []  # not empty once every slot is held: an OSError before that is the taking's
    waiting = []  # the resources it had to wait for, the last one is the one missing on a timeout

    def should_cancel():  # a signal first: with both, the signal is the reason
        return sigs.cancelled() or (deadline is not None and time.monotonic() >= deadline)

    def on_wait(resource):
        waiting.append(resource)
        if args.timeout != 0:
            _say("hold.waiting", lang, resource=resource, holder=_holder_text(resource, caps.get(resource, 1), lang))

    ran = False  # the order ran: a terminal signal that arrives late already reached it
    # With --app, the process is registered as `hold` of that application while it runs (informative only: a
    # registry that fails changes nothing, invariant 17). Inside `_blocked`, so a signal cannot cut a write.
    registration = registry.registered(args.app, "hold") if args.app else contextlib.nullcontext()
    with _blocked() as (mask, late), registration:
        try:
            with slots.hold(args.names, should_cancel, on_wait, app=args.app):
                taken.append(True)
                if args.evict_ollama:
                    evicted = ollama.evict({}, sigs.cancelled, wait_s=EVICT_WAIT_S, poll_s=min(1.0, EVICT_WAIT_S))
                    if evicted:
                        _say("hold.evicted", lang, models=", ".join(evicted))
                if sigs.cancelled():
                    raise machine_lock.WaitCancelled()
                code, killed_by, ran = _run(order, sigs, mask, lang)
        except machine_lock.WaitCancelled:
            if sigs.got is None:  # not a signal: the deadline
                missing = waiting[-1] if waiting else ",".join(slots.ordered(args.names))
                _say("hold.timeout", lang, resource=missing, timeout=args.timeout_text)
                code, killed_by = EXIT_TIMEOUT, None
            else:
                _say("hold.cancelled", lang, signal=signal.Signals(sigs.got).name)
                code, killed_by = 128 + sigs.got, sigs.got
        except GrunError as exc:
            if exc.code == "slots.lock_failed" and exc.params.get("path") == str(paths.machine_lock_path()):
                exc = GrunError("hold.lock_failed", **exc.params)  # the message grun hold gpu always gave
            _say("hold.failed", lang, message=exc.message(lang))
            code, killed_by = EXIT_GRUN, None
        except OSError as exc:
            if taken:
                raise
            # flock failed for another reason than "busy" (ENOLCK on some network file systems...)
            failure = GrunError("hold.lock_failed", path=str(paths.machine_lock_path()),
                                reason=exc.strerror or str(exc))
            _say("hold.failed", lang, message=failure.message(lang))
            code, killed_by = EXIT_GRUN, None
    if killed_by is not None:
        return code, killed_by
    # A signal that arrived after the last sigtimedwait (whatever the path) could not be forwarded nor cancel
    # anything: it ends grun hold as a cancel does. One the kernel generated (terminal) while the order ran already
    # reached the order, which survived it: it is dropped.
    late_sigs = [info.si_signo for info in late if not (ran and info.si_code == SI_KERNEL)]
    if late_sigs:
        return 128 + late_sigs[0], late_sigs[0]
    return code, None
