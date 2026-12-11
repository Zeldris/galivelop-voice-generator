"""Audit the finished audio of a project against its stored scripts (0.5.0, step P9). Only warns.

The audio is found as `gvoice.final_audio` says; its chunk is the one of that key in `gvoice.script_store`, and the
report names it by that key, the one the ear notes use. An audio without a chunk is said so in the report, never
guessed. The recogniser runs once over the audios that have phonemes to compare, under the machine lock and the memory
limits of the profile.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import audit_report, final_audio, limits, machine_lock, paths, phonetics, recognizer, script_store
from .engine_qwentts import MemoryWatch
from .errors import GvoiceError

LANGUAGES = (script_store.PHONETIC,)


def script_key(entries: dict, key: str):
    """The stored key of the audio `key` (``page/nn-section``), or None."""
    for candidate in (key, final_audio.page_name(key)):
        if candidate in entries:
            return candidate
    return None


def find_audios(folder: Path, only=()) -> dict:
    """``{page/nn-section: wav}`` of `folder`; `only` restricts it to those keys or whole pages,
    named with or without the folder prefix."""
    found = {p.relative_to(folder).with_suffix("").as_posix(): p for p in sorted(folder.glob("*/*.wav"))}
    if not found:
        raise GvoiceError("audit.no_audio", path=str(folder))
    if not only:
        return found
    chosen = {}
    for wanted in only:
        name = final_audio.page_name(wanted)
        match = {k: v for k, v in found.items()
                 if name in (final_audio.page_name(k), final_audio.page_name(k.split("/")[0]))}
        if not match:
            raise GvoiceError("audit.unknown_audio", audio=wanted, path=str(folder))
        chosen.update(match)
    return chosen


def run(project: str, language: str, only=(), final=None, should_cancel: Callable[[], bool] = lambda: False,
        on_wait=None) -> list:
    """The `audit_report.Chunk` of every audio. Raises `GvoiceError`, `engine.EngineError` (``engine.low_memory``),
    `engine.Cancelled` or `machine_lock.WaitCancelled`."""
    if language not in LANGUAGES:
        raise GvoiceError("audit.language_unavailable", language=language)
    folder = (Path(final).expanduser() if final else final_audio.final_dir(project)) / language
    audios = find_audios(folder, only)
    store = script_store.load(project).get(language, {})
    entries = {k: store[script_key(store, k)] for k in audios if script_key(store, k) is not None}
    batch = [{"id": k, "audio": str(audios[k])} for k, e in entries.items()
             if any(w["phones"] for w in e["words"] or ())]
    heard = {k: [] for k in audios}
    if batch:
        machine = limits.load_machine()
        with machine_lock.hold(should_cancel, on_wait):
            limits.check_memory(limits.available_memory_mb(), machine)
            heard.update(recognizer.recognize(batch, should_cancel=should_cancel, on_tick=MemoryWatch(machine)))
    built = audit_report.build(phonetics.load_rules(language), entries, heard)
    out = []
    for chunk in built:
        key = script_key(store, chunk.key)
        if key is None:
            out.append(replace(chunk, status="no_script"))
        else:  # with both folders of a page, the prefixed audio keeps its own name
            out.append(replace(chunk, key=key) if key not in audios else chunk)
    return sorted(out, key=lambda c: c.key)


def save(project: str, language: str, text: str) -> Path:
    """Write the report under the project's data folder; each run has its own file."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = paths.project_data_dir(project) / "audit" / ("%s-%s.txt" % (language, stamp))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")
    return path
