"""`grun status`: who is on the machine, who waits, in which port, and what Ollama has loaded (D-23, DDD §9.2).

`collect` is a pure read, like `grun doctor` (D-15): it creates no file or folder and takes no lock. It only reports;
the exit code is 0 when it could read (the warnings are in the output; `doctor` exits 1 for those that are its
problems, never for Ollama without `gpu`, Q-80)."""
from __future__ import annotations

import argparse
import os
import sys
import urllib.error
from pathlib import Path

from . import doctor, i18n, machine_lock, ollama, paths, registry, slots
from .errors import GrunError

SCHEMA = "grun.status/0"
TIMEOUT_S = 2.0


def _int(value, low=1, high=2 ** 31 - 1):
    """`value` if it is an integer in range (not a bool), else ``None``."""
    return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else None


def _text(value):
    return value if isinstance(value, str) else None


def _data(value):
    """The data folder of a record if it is an absolute path without NUL, else ``None``."""
    return value if isinstance(value, str) and os.path.isabs(value) and "\x00" not in value else None


def _queue(data):
    """The queue counters of an application's data folder, or ``None`` without folder (read without lock)."""
    data = _data(data)
    if data is None:
        return None
    exists, entries, error = doctor._read_queue(paths.queue_path(Path(data)))
    counts = {}
    for entry in entries or ():
        counts[entry["state"]] = counts.get(entry["state"], 0) + 1
    return {"exists": exists, "readable": error is None, "counts": counts}


def _ollama() -> dict:
    """``{url, reachable, loaded}`` from a single ``GET /api/ps`` with a short timeout, to a local host only
    (invariant 11). Not local, refused, a timeout, a redirect or an error status: not reachable. A body that is too
    big, not JSON or of an odd shape: reachable with nothing loaded. Never an exception."""
    url = os.environ.get(ollama.URL_ENV) or ollama.DEFAULT_URL
    try:
        url = ollama.check_local(url)  # invariant 11: never ask a host that is not local
        raw = ollama._request(url, "/api/ps", timeout=TIMEOUT_S)
    except Exception as exc:  # not local, refused, timeout, redirect, bad answer: not reachable, never an exception
        if isinstance(exc, urllib.error.HTTPError):
            exc.close()  # a redirect or an error status carries the open answer
        return {"url": url, "reachable": False, "loaded": []}
    return {"url": url, "reachable": True, "loaded": ollama.names(raw)}


def ollama_check(gpu) -> tuple:
    """``(ollama, gpu, models)``: the state of Ollama (`_ollama`), the ``(busy, holder)`` of ``gpu`` to report and
    the models loaded with ``gpu`` free (D-24), ``[]`` when there is nothing to warn about. `gpu` is the probe made
    before asking Ollama; when it says free and Ollama has models, ``gpu`` is probed again and that second probe is
    the one returned, so that whoever took it between both reads is not reported and the report agrees with
    itself. ``gpu`` busy or that cannot be probed: no warning. Shared by `grun status` and `grun doctor`."""
    state = _ollama()
    models = []
    if state["reachable"] and state["loaded"] and gpu[0] is False:
        gpu = slots.probe("gpu", 0)
        if gpu[0] is False:
            models = state["loaded"]
    return state, gpu, models


def _waits() -> dict:
    """``{resource: [wait]}`` of the live wait records with a resource name, in the order `registry.waits` gives."""
    out = {}
    for item in registry.waits():
        w = item["record"]
        resource = w.get("resource")
        if not item["alive"] or not isinstance(resource, str) or not registry.safe_name(resource):
            continue
        entry = w.get("entry")
        out.setdefault(resource, []).append({
            "app": _text(w.get("app")), "pid": w["pid"], "resource": resource, "since": _text(w.get("since")),
            "entry": entry if isinstance(entry, str) or _int(entry, -2 ** 53, 2 ** 53) is not None else None})
    return out


def resources(gpu=None):
    """``(resources, warnings)``: ``gpu`` (``busy``, ``holder``, ``capacity``, ``waits``) and every other known
    resource (``capacity``, ``slots`` from `slots.slots_status`, ``waits``), in the fixed order. A broken
    ``resources.json`` is the warning ``bad_resources`` (``path``, ``field``) and only ``gpu`` is listed. ``slots``
    has the slots ``0`` to ``capacity - 1`` and, after them, the higher ones still held after the capacity was
    lowered (`slots.over_capacity`, Q-77; not a warning here: `grun doctor` would make it a problem, and it is an
    allowed state, Q-75). `gpu`, when given, is the ``(busy, holder)`` already probed (`ollama_check`). A pure
    read, shared by `grun status` and `grun doctor`: it creates nothing."""
    warnings = []
    try:
        known = slots.known()
    except GrunError as exc:
        warnings.append({"code": "bad_resources", "params": {"path": exc.params.get("path"),
                                                             "field": exc.params.get("field")}})
        known = [("gpu", 1)]
    waits = _waits()
    if gpu is None:
        gpu = slots.probe("gpu", 0)
    out = {"gpu": {"busy": gpu[0], "holder": gpu[1] or {}, "capacity": 1,
                   "waits": waits.get("gpu", [])}}
    for name, capacity in known:
        if name != "gpu":
            out[name] = {"capacity": capacity,
                         "slots": slots.slots_status(name, capacity) + slots.over_capacity(name, capacity),
                         "waits": waits.get(name, [])}
    return out, warnings


def collect() -> dict:
    """The ``grun.status/0`` report. A pure read (see the module)."""
    ollama_, gpu, models = ollama_check(slots.probe("gpu", 0))
    resources_, found = resources(gpu=gpu)
    apps = []
    for item in registry.records():
        record = item["record"]
        if not item["alive"]:
            continue
        if not isinstance(record.get("app"), str):
            continue
        roles = record.get("roles")
        apps.append({"app": record["app"], "pid": record["pid"],
                     "roles": [r for r in roles if r in registry.ROLES] if isinstance(roles, list) else [],
                     "port": registry._port(record.get("port")), "data": _data(record.get("data")),
                     "since": _text(record.get("since")), "queue": _queue(record.get("data"))})
    warnings = [{"code": "status." + f["code"], "params": f["params"]} for f in found + registry.findings()]
    warnings += [{"code": "status.slot_over_capacity",
                  "params": {"resource": name, "slot": s["slot"], "capacity": res["capacity"]}}
                 for name, res in resources_.items() if name != "gpu"
                 for s in res["slots"] if s["slot"] >= res["capacity"] and s["busy"] is True]
    if models:
        warnings.append({"code": "status.ollama_without_gpu", "params": {"models": ", ".join(models)}})
    return {"schema": SCHEMA, "resources": resources_,
            "apps": apps, "ollama": ollama_, "warnings": warnings}


def resource_lines(resources, t) -> list:
    """The text of every resource but ``gpu``: one line per resource, one per held or unknown slot (also those above
    the capacity, which never count as free nor in use of the capacity), one per wait. `t` makes every value
    printable (the holder and the waits are written by others)."""
    q = lambda v: "?" if v is None else v
    lines = []
    for name, res in resources.items():
        if name == "gpu":
            continue
        free = sum(1 for s in res["slots"] if s["busy"] is False and s["slot"] < res["capacity"])
        lines.append(t("status.resource", resource=name, free=free, capacity=res["capacity"]))
        for s in res["slots"]:
            h = s["holder"]
            if s["busy"] is None:
                lines.append(t("status.slot_unknown", slot=s["slot"]))
            elif s["busy"] and h:
                lines.append(t("status.slot_busy", slot=s["slot"], app=q(h.get("app")), entry=q(h.get("entry")),
                               pid=q(h.get("pid")), since=q(h.get("since"))))
            elif s["busy"]:
                lines.append(t("status.slot_busy_unknown", slot=s["slot"]))
        for w in res["waits"]:
            lines.append(t("status.wait", resource=name, app=q(w.get("app")), entry=q(w.get("entry")),
                           pid=q(w.get("pid")), since=q(w.get("since"))))
    return lines


def render(report: dict, lang: str | None = None) -> str:
    """The report as readable text in `lang` (default: the environment's), every value made printable."""
    lang = lang or i18n.default_lang()
    t = lambda key, **params: i18n.t(key, lang, **{k: doctor._plain(v) for k, v in params.items()})
    q = lambda v: "?" if v is None else v
    lines = [t("status.title")]
    gpu = report["resources"]["gpu"]
    if gpu["busy"] is None:
        lines.append(t("status.gpu_unknown"))
    elif not gpu["busy"]:
        lines.append(t("status.gpu_free"))
    elif gpu["holder"]:
        h = gpu["holder"]
        lines.append(t("status.gpu_busy", app=q(h.get("app")), entry=q(h.get("entry")), pid=q(h.get("pid")),
                       since=q(h.get("since"))))
    else:
        lines.append(t("status.gpu_busy_unknown"))
    for w in gpu["waits"]:
        lines.append(t("status.wait", resource=q(w.get("resource")), app=q(w.get("app")), entry=q(w.get("entry")),
                       pid=q(w.get("pid")), since=q(w.get("since"))))
    lines += resource_lines(report["resources"], t)
    if not report["apps"]:
        lines.append(t("status.apps_none"))
    for a in report["apps"]:
        roles = a["roles"] if isinstance(a["roles"], list) else []
        lines.append(t("status.app", app=q(a["app"]), pid=q(a["pid"]), roles=", ".join(map(str, roles)) or "-",
                       port=q(a["port"]) if a["port"] is not None else "-",
                       data=q(a["data"]) if a["data"] is not None else "-"))
        queue = a["queue"]
        if queue and queue["readable"]:
            counts = ", ".join("%s %d" % (s, queue["counts"][s]) for s in doctor.STATES if s in queue["counts"])
            lines.append(t("status.app_queue", counts=counts or t("status.empty")))
    o = report["ollama"]
    if o["reachable"]:
        lines.append(t("status.ollama_up", url=o["url"], models=", ".join(o["loaded"]) or t("status.none")))
    else:
        lines.append(t("status.ollama_down", url=o["url"]))
    if report["warnings"]:
        lines.append(t("status.warnings"))
        lines += ["- " + t(w["code"], **w["params"]) for w in report["warnings"]]
    else:
        lines.append(t("status.ok"))
    return "\n".join(lines)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        raise SystemExit(2)


def main(argv=None) -> int:
    """``python -m grun status [--json] [--lang xx]``. Exit 0 when it could read, 2 on bad usage."""
    parser = _Parser(prog="grun status")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--lang", help="language of the text (default: the environment's)")
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    lang = i18n.normalise(args.lang) if args.lang else None
    report = collect()
    print(doctor._json(report) if args.json else render(report, lang))
    return 0
