"""The person's ear notes per chunk (0.5.0, step P8): what they heard, to calibrate the phoneme audit.

A note says, for one chunk (a `key`, as in an order) and optionally one second of it, whether the person heard a
pronunciation problem: `{"at_s": 1.4, "verdict": "bad"|"ok", "rule": "gl-x"|None, "note": "...", "at": "<ISO UTC>"}`.
They live in `<data>/projects/<project>/ear-notes.json`, as `{"version": 1, "notes": {<key>: [note, ...]}}`.

`calibrate` sets the audit findings (`gvoice.phoneme_audit.Finding`) against the notes and counts, per rule, how many
the ear confirmed, how many were false alarms and how many problems the audit missed. The audit never decides a take;
when ear and audit disagree it is the audit (its rules) that gets fixed.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from grun import fsutil

from . import paths
from .errors import GvoiceError

VERDICTS = ("bad", "ok")
NEAR_S = 0.5  # a finding and a note this close (seconds) talk about the same place


def notes_path(project: str) -> Path:
    return paths.project_data_dir(project) / "ear-notes.json"


def load(project: str) -> dict:
    """`{key: [note]}` of `project` (empty when it has none); raises `GvoiceError` if the file is unreadable."""
    path = notes_path(project)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        notes = data["notes"]
        if data.get("version") != 1 or not isinstance(notes, dict):
            raise ValueError("version")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise GvoiceError("ear_notes.unreadable", path=str(path), reason=str(exc))
    return notes


def _save(project: str, notes: dict) -> None:
    path = notes_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".ear-notes.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "notes": notes}, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def add(project: str, key: str, verdict: str, at_s: float | None = None, rule: str | None = None,
        note: str = "") -> dict:
    """Append a note to chunk `key` and return it."""
    paths.check_key(key)
    if verdict not in VERDICTS:
        raise GvoiceError("ear_notes.bad_verdict", verdict=str(verdict))
    if at_s is not None and (isinstance(at_s, bool) or not isinstance(at_s, (int, float)) or not math.isfinite(at_s)
                             or at_s < 0):
        raise GvoiceError("ear_notes.bad_time", at_s=str(at_s))
    item = {"at_s": at_s, "verdict": verdict, "rule": rule, "note": note,
            "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    with fsutil.lock(notes_path(project)):  # two adds at once would each save only its own note
        notes = load(project)
        notes.setdefault(key, []).append(item)
        _save(project, notes)
    return item


def _near(finding_at, note_at) -> bool:
    return finding_at is None or note_at is None or abs(finding_at - note_at) <= NEAR_S


def calibrate(findings: dict, notes: dict) -> dict:
    """`{key: [Finding]}` against `{key: [note]}` → `{rule_id | "(none)": {"confirmed", "false_alarm", "missed"}}`.

    A finding is *confirmed* when a "bad" note of its chunk is near it, a *false alarm* when only "ok" notes are, and
    counts for neither when the chunk has no note there (not listened to). A "bad" note no finding is near is a
    *missed* problem, under its own `rule` (or "(none)"). Findings with no rule count under "(none)"."""
    out: dict = {}

    def row(rule):
        return out.setdefault(rule or "(none)", {"confirmed": 0, "false_alarm": 0, "missed": 0})

    for key in set(findings) | set(notes):
        fs, ns = findings.get(key, []), notes.get(key, [])
        for f in fs:
            near = [n for n in ns if _near(f.at_s, n.get("at_s"))]
            verdict = "confirmed" if any(n["verdict"] == "bad" for n in near) else \
                "false_alarm" if near else None
            if verdict:
                for rule in (f.rules or (None,)):
                    row(rule)[verdict] += 1
        for n in ns:
            if n["verdict"] == "bad" and not any(_near(f.at_s, n.get("at_s")) for f in fs):
                row(n.get("rule"))["missed"] += 1
    return out
