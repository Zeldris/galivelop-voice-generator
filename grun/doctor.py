"""`grun doctor`: who holds the machine lock, what waits in the queue, which entries are orphans, which locks are taken.

`diagnose` is a pure read (D-15): it creates no file or folder, takes no lock (the probes of `machine_lock` and
`fsutil.held` are shared and non-blocking), recovers nothing and never writes ``queue.json``; it reports, it does not
repair. Lock files are never deleted (invariant 5). `diagnose` is public API (``gimg doctor`` calls it) and prints
nothing; `main` is the command line."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import fsutil, i18n, paths, registry, slots
from .errors import GrunError

STATES = ("queued", "running", "done", "failed", "cancelled")  # as in `queue.STATES`
LOCKS = (("worker.lock", paths.worker_lock_path), ("queue.json.lock", paths.queue_lock_path),
         ("serve.lock", lambda data: Path(data) / "serve.lock"))


def _valid(data) -> bool:
    """The criterion of `Queue._load` for a readable queue (without raising)."""
    return (isinstance(data, dict) and isinstance(data.get("entries"), list)
            and type(data.get("nextId")) is int
            and all(isinstance(e, dict) and e.get("state") in STATES and type(e.get("id")) is int
                    for e in data["entries"]))


def _pos(entry: dict):
    """Run order of a queued entry, as `queue._pos`: its ``position`` (else its id), then its id."""
    pos = entry.get("position")
    return (pos if isinstance(pos, (int, float)) and not isinstance(pos, bool) else entry["id"], entry["id"])


def _plain(value) -> str:
    """`value` as text with control characters (terminal escape sequences, newlines), Unicode bidi controls, line
    or paragraph separators and lone surrogates (non UTF-8 paths) written as ``\\xNN`` (``\\uNNNN`` above 0xff)."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069\ud800-\udfff]",
                  lambda m: ("\\x%02x" if ord(m.group()) <= 0xff else "\\u%04x") % ord(m.group()), str(value))


def _json(report: dict) -> str:
    """The report as JSON. Non-ASCII text stays as it is, but lone surrogates (non UTF-8 paths) are written as
    ``\\udcxx`` escapes: they cannot be encoded as UTF-8. Parsing gives the same string back, except for a high
    surrogate right before a low one: JSON joins that pair into one character."""
    text = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
    return re.sub(r"[\ud800-\udfff]", lambda m: "\\u%04x" % ord(m.group()), text)


def _exists(path: Path) -> bool:
    """`path.exists()` that is False, not an exception, when the folder cannot be searched (EACCES)."""
    try:
        return path.exists()
    except OSError:
        return False


def _read_queue(path: Path):
    """``(exists, entries or None, error code or None)`` without creating anything. `exists` is False only when
    there is no such file (FileNotFoundError); a queue that cannot be read at all (a path through a file, no access)
    is ``True`` with an error, so that the report says "unreadable" and not "does not exist yet"."""
    try:
        data = fsutil.read_json_as(path, "queue.corrupt")
    except FileNotFoundError:
        return False, [], None
    except GrunError:  # unusable, also a path through a file or a symlink loop
        return True, None, "queue.corrupt"
    if not _valid(data):
        return True, None, "queue.corrupt"
    return True, data["entries"], None


def _running(entries) -> list:
    """The ids of the ``running`` entries, sorted."""
    return sorted(e["id"] for e in entries or () if e["state"] == "running")


def diagnose(data, *, app: str | None = None) -> dict:
    """The state of the machine lock, the queue of `data`, its orphans, its locks, the resources and Ollama, with the
    ``problems`` and the ``warnings`` (Ollama with models and ``gpu`` free, D-24: never a problem, Q-80). A pure
    read (see the module): Ollama is asked only ``GET /api/ps``, on a local host, with a short timeout."""
    data = Path(data)
    from . import status  # here: `status` imports this module
    problems = []
    # gpu, Ollama (one GET /api/ps, local only) and gpu again if Ollama has models: the probe that `machine`,
    # `resources` and the warning share (D-24, Q-80)
    ollama, (busy, holder), models = status.ollama_check(slots.probe("gpu", 0))
    warnings = [{"code": "doctor.ollama_without_gpu", "params": {"models": ", ".join(models)}}] if models else []
    machine = {"path": str(paths.machine_lock_path()), "busy": busy, "holder": holder}
    if busy and holder == {}:
        problems.append({"code": "doctor.machine_holder_unknown", "params": {"path": machine["path"]}})

    if busy is None:
        problems.append({"code": "doctor.machine_busy_undetermined", "params": {"path": machine["path"]}})

    qpath = paths.queue_path(data)
    read = _read_queue(qpath)
    locks = []
    for name, locate in LOCKS:
        path = locate(data)
        locks.append({"name": name, "path": str(path), "held": fsutil.held(path), "exists": _exists(path)})
    worker = locks[0]["held"]  # worker.lock; None: not known, so no orphan is declared
    orphans = _running(read[1]) if worker is False else []
    if orphans:  # the worker may have finished between the read and the probe: only what a fresh read confirms
        read = _read_queue(qpath)
        locks[0]["held"] = worker = fsutil.held(Path(locks[0]["path"]))  # a worker may have started in between
        orphans = sorted(set(orphans) & set(_running(read[1]))) if worker is False else []

    exists, entries, error = read
    counts = {}
    for entry in entries or ():
        counts[entry["state"]] = counts.get(entry["state"], 0) + 1
    queue = {"path": str(qpath), "exists": exists, "readable": error is None,
             "paused": _exists(paths.pause_path(data)), "counts": counts,
             "queued": [e["id"] for e in sorted((e for e in entries or () if e["state"] == "queued"), key=_pos)],
             "running": _running(entries), "error": error}
    if error:
        problems.append({"code": "doctor.queue_unreadable", "params": {"path": str(qpath), "error": error}})
    problems += [{"code": "doctor.lock_unknown", "params": {"name": lock["name"], "path": lock["path"]}}
                 for lock in locks if lock["held"] is None]
    if orphans:
        problems.append({"code": "doctor.orphans", "params": {"count": len(orphans),
                                                               "ids": ", ".join(str(i) for i in orphans)}})
    resources, found = status.resources(gpu=(busy, holder))
    problems += [{"code": "doctor.slot_busy_undetermined",
                  "params": {"resource": name, "slot": s["slot"], "path": str(paths.slot_path(name, s["slot"]))}}
                 for name, res in resources.items() if name != "gpu" for s in res["slots"]
                 if s["busy"] is None and s["slot"] < res["capacity"]]  # above it: grun hold never uses it (Q-77)
    problems += [{"code": "doctor." + f["code"], "params": f["params"]} for f in found + registry.findings()]
    return {"app": app, "machine": machine, "queue": queue, "orphans": orphans, "locks": locks,
            "resources": resources, "ollama": ollama, "problems": problems, "warnings": warnings}


def render(report: dict, lang: str | None = None) -> str:
    """The report as readable text in `lang` (default: the environment's)."""
    lang = lang or i18n.default_lang()
    # Text output only: every value is made printable here (the JSON report stays raw).
    t = lambda key, **params: i18n.t(key, lang, **{k: _plain(v) for k, v in params.items()})
    lines = [t("doctor.title")]
    if report.get("app"):
        lines.append(t("doctor.app", app=report["app"]))
    machine = report.get("machine")
    if machine:
        if machine["busy"] is None:
            lines.append(t("doctor.machine_unknown", path=machine["path"]))
        elif not machine["busy"]:
            lines.append(t("doctor.machine_free", path=machine["path"]))
        elif machine["holder"]:
            h = machine["holder"]
            lines.append(t("doctor.machine_busy", path=machine["path"], app=h.get("app") or "?",
                           entry=h.get("entry") if h.get("entry") is not None else "?",
                           pid=h.get("pid") if h.get("pid") is not None else "?",
                           since=h.get("since") or "?"))
        else:
            lines.append(t("doctor.machine_busy_unknown", path=machine["path"]))
    queue = report.get("queue")
    if queue:
        if not queue["exists"]:
            lines.append(t("doctor.queue_missing", path=queue["path"]))
        elif queue["readable"]:
            counts = ", ".join("%s %d" % (s, queue["counts"][s]) for s in STATES if s in queue["counts"])
            lines.append(t("doctor.queue", path=queue["path"], counts=counts or t("doctor.empty")))
            if queue["queued"]:
                lines.append(t("doctor.queue_order", ids=", ".join(str(i) for i in queue["queued"])))
            if queue["running"]:
                lines.append(t("doctor.queue_running", ids=", ".join(str(i) for i in queue["running"])))
        if queue["paused"]:
            lines.append(t("doctor.queue_paused"))
    if report.get("resources"):
        from . import status  # here: `status` imports this module
        lines += status.resource_lines(report["resources"], t)
    for lock in report.get("locks", ()):
        state = "unknown" if lock["held"] is None else "held" if lock["held"] else "free" if lock["exists"] else "absent"
        lines.append(t("doctor.lock_" + state, name=lock["name"], path=lock["path"]))
    o = report.get("ollama")
    if o:
        lines.append(t("status.ollama_up", url=o["url"], models=", ".join(o["loaded"]) or t("status.none"))
                     if o["reachable"] else t("status.ollama_down", url=o["url"]))
    problems = report.get("problems", [])
    if problems:
        lines.append(t("doctor.problems"))
        lines += ["- " + t(p["code"], **p["params"]) for p in problems]
    else:
        lines.append(t("doctor.ok"))
    warnings = report.get("warnings") or []
    if warnings:  # never a problem: they do not change the exit code (Q-80)
        lines.append(t("doctor.warnings"))
        lines += ["- " + t(w["code"], **w["params"]) for w in warnings]
    return "\n".join(lines)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        raise SystemExit(2)


def main(argv=None) -> int:
    """``python -m grun doctor --data <dir> [--json] [--lang xx]``. Exit 0 without problems, 1 with problems, 2 on bad
    usage; the warnings never change it (Q-80). A `GrunError` becomes a problem, never a traceback."""
    parser = _Parser(prog="grun")
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("doctor", help="report the machine lock, the queue, the orphans and the locks")
    cmd.add_argument("--data", required=True, help="the application's data folder")
    cmd.add_argument("--json", action="store_true", help="print the report as JSON")
    cmd.add_argument("--lang", help="language of the text (default: the environment's)")
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    lang = i18n.normalise(args.lang) if args.lang else None
    try:
        report = diagnose(Path(args.data))
    except GrunError as exc:
        report = {"app": None, "machine": None, "queue": None, "orphans": [], "locks": [],
                  "resources": None, "ollama": None, "warnings": [],
                  "problems": [{"code": "doctor.error", "params": {"message": exc.message(lang)}}]}
    if args.json:
        print(_json(report))
    else:
        print(render(report, lang))
    return 1 if report["problems"] else 0
