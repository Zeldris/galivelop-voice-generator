"""`gvoice status`: does the interface run, and what is it doing? The ``gvoice.status/1`` report (P-k4f7q6), with the
shape of ``gvig.status/1`` where both say the same (`docs/api.md`).

A pure read that never fails and never waits: it only probes the locks for an instant and keeps none, creates no file
and does not recover the queue (`queue.list_entries` would). What cannot be known is ``null``. The parts are
independent: the server is found in grun's registry, the worker by its lock and the job in the queue file, so a
`gvoice work` without interface shows up too."""
from __future__ import annotations

import contextlib
import json
import os
import socket

from grun import registry

from . import __version__, limits, machine_lock, orders, paths, queue, server

SCHEMA = "gvoice.status/1"
APP = "gvoice"  # the name `server.serve`, the worker and the machine lock use
PROBE_S = 0.3  # loopback answers at once; the reader of this report gives up after 5 s


def _server_record() -> "dict | None":
    """The live record of the interface on this data folder (one without a folder counts: `serve` could not tell it)."""
    try:
        data = os.path.abspath(str(paths.data_dir()))
    except (OSError, RuntimeError, ValueError):  # as `server.serve`
        data = None
    for item in registry.records():
        record = item["record"]
        if item["alive"] and record.get("app") == APP and "server" in (record.get("roles") or ()) \
                and record.get("data") in (None, data):
            return record
    return None


def _url(port) -> "str | None":
    """The address of the interface. The registry has no host, so ask which loopback address answers on `port`."""
    if not isinstance(port, int):
        return None
    for host in ("127.0.0.1", "::1"):
        with contextlib.suppress(OSError, OverflowError):
            socket.create_connection((host, port), PROBE_S).close()
            break
    else:
        host = "127.0.0.1"
    return "http://%s:%d" % (server.url_host(host), port)


def _running_entry() -> "dict | None":
    """The entry the queue file says is running. The file is replaced atomically, so it is read without its lock."""
    try:
        entries = json.loads(queue.queue_path().read_text(encoding="utf-8"))["entries"]
        return next((e for e in entries if e["state"] == "running" and isinstance(e["id"], int)), None)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError):
        return None


def _model(entry: dict) -> "dict | None":
    """The model used by the job that holds the machine (`entry`). It may not be loaded yet (the job can be waiting for
    free memory). ``memoryBytes`` is always null: the engine does not say it. The take filter uses no voice model."""
    holder = machine_lock.holder() or {}
    if holder.get("app") != APP or holder.get("entry") != entry["id"]:
        return None
    name, kind = None, entry.get("kind")
    try:
        if kind == "voice":
            name = (limits.load_machine().get("models") or {}).get("design")
        elif kind == "line":
            name = queue.production_model(entry["project"])
        elif kind == "prints":  # made one by one, in this order
            name = next(iter(orders.missing_prints(entry["project"], entry["key"], entry["take"])), None)
    except Exception:  # a report never fails for a project, order or profile that cannot be read
        return None
    return {"name": name, "memoryBytes": None} if name else None


def collect() -> dict:
    """The report; every key is always there."""
    record = _server_record()
    port = record.get("port") if record else None
    try:
        worker = queue.worker_alive() is True
    except (OSError, RuntimeError):
        worker = False
    entry = _running_entry() if worker else None  # without a worker, a running entry is an orphan
    return {
        "schema": SCHEMA, "running": record is not None, "pid": record["pid"] if record else None,
        "url": _url(port), "port": port, "startedAt": record.get("since") if record else None,
        "version": __version__ if record else None, "worker": worker,
        "model": _model(entry) if entry else None,
        "job": {"id": entry["id"], "kind": entry.get("kind"), "project": entry.get("project"),
                "order": entry.get("key"), "since": entry.get("startedAt"),
                "progress": entry.get("progress")} if entry else None}
