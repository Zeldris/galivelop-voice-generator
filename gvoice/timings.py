"""``gvoice timings``: when each word and each sound of a known text is said in a finished audio (P-59774g).

The expected phonemes come from `gvoice.espeak` (es and en; Galician is not measured). `verif/timings.py`, an external
process handled like the recogniser (`recognizer.run_engine`), aligns them; here are the folding (which symbols of the
recogniser count as each phoneme), the checks and the ``gvoice.timings/1`` document (`schemas/timings.schema.json`,
docs/api.md). ``GVOICE_TIMINGS_SCRIPT`` names a script that replaces interpreter and aligner (tests,
`tests/fake_timings.py`). Nothing is imported from ``verif/``.

The times hold only for the file whose sha256 the document carries.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Callable

from . import espeak, limits, machine_lock, phoneme_audit, recognizer, schema, verifier
from .engine_qwentts import MemoryWatch
from .errors import GvoiceError

SCHEMA = "gvoice.timings/1"
LANGUAGES = ("es", "en")
SCRIPT_ENV = "GVOICE_TIMINGS_SCRIPT"
SCRIPT = recognizer.SCRIPT.parent / "timings.py"
STOPS = frozenset("p t k b d ɡ tʃ dʒ".split())  # they start at the closure
MIN_HEARD = 0.85  # share of the sounds heard: below it, the text is not the one of the audio
MIN_UNWRITTEN = 2  # sounds with no text in one gap from which the text does not cover the audio
MAX_AUDIO_S = 600


class TimingsError(GvoiceError):
    """No times for this audio and text; `code` is ``timings.*``."""


def symbols(phone: str, language: str) -> list:
    """The symbols of the recogniser that count as `phone`: the ones folded into it, or into one accepted for it."""
    tables = phoneme_audit.folding(language)
    wanted = {phone} | {heard for expected, heard in tables.accepted if expected == phone}
    if phone in tables.glides:
        wanted.add(tables.glides[phone])
    found = {p for p in wanted if p not in tables.heard}  # a folded symbol does not stand for itself
    found.update(symbol for symbol, parts in tables.heard.items() if wanted.intersection(parts))
    return sorted(found)


def request(words: list, language: str) -> list:
    """The ``words`` of an item of the aligner for the `cotovia.Word`s of a text."""
    return [[{"phone": p, "symbols": symbols(p, language), "stop": p in STOPS} for p in w.phones] for w in words]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise TimingsError("timings.audio_unreadable", path=str(path), reason=str(exc)) from None
    return digest.hexdigest()


def _result(raw: bytes, words: list) -> dict:
    """The one result of the aligner; `TimingsError` ``timings.bad_output`` if it breaks the contract."""
    number = recognizer._number
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=verifier._unique_keys)
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("results"), list):
            raise ValueError('expected {"version": 1, "results": [...]}')
        if len(data["results"]) != 1 or not isinstance(data["results"][0], dict) or data["results"][0].get("id") != "a":
            raise ValueError("expected one result, with the id asked")
        result = data["results"][0]
        if "error" in result:
            if result["error"] not in ("too_long", "unreadable") or not isinstance(result.get("reason"), str):
                raise ValueError("not an error of the aligner: %.80r" % (result["error"],))
            return result
        if not (all(number(result.get(k)) for k in ("duration_s", "heard", "unwritten", "unwritten_at_s"))
                and "words" in result):
            raise ValueError("a result needs duration_s, heard, unwritten, unwritten_at_s and words")
        times = result["words"]
        if times is None:
            if result["heard"] >= MIN_HEARD and result["unwritten"] < MIN_UNWRITTEN:
                raise ValueError("no times and no reason for it")
        else:
            if not (isinstance(times, list) and all(isinstance(w, list) for w in times)
                    and [len(w) for w in times] == [len(w.phones) for w in words]):
                raise ValueError("the words answered are not the ones asked")
            for item in (s for w in times for s in w):
                if not (isinstance(item, list) and len(item) == 3 and number(item[0]) and number(item[1])
                        and type(item[2]) is bool):
                    raise ValueError("not a [start_s, end_s, heard]: %.80r" % (item,))
        return result
    except (ValueError, OverflowError, RecursionError) as exc:
        raise TimingsError("timings.bad_output", reason=str(exc)) from None


def build(language: str, file: str, sha256: str, words: list, times: list, duration_s: float) -> dict:
    """The document: `words` (`cotovia.Word`) with their `times` as the aligner gives them; a silence per gap."""
    duration = round(duration_s, 3)

    def at(seconds):
        return min(round(seconds, 3), duration)

    out = []
    for word, found in zip(words, times):
        phones = [{"phone": p, "startS": at(start), "endS": at(end), "heard": heard}
                  for p, (start, end, heard) in zip(word.phones, found)]
        out.append({"text": word.text, "startS": phones[0]["startS"], "endS": phones[-1]["endS"], "phones": phones})
    edges = zip([0.0] + [w["endS"] for w in out], [w["startS"] for w in out] + [duration])
    silences = [{"startS": start, "endS": end} for start, end in edges if end > start]
    return {"schema": SCHEMA, "language": language, "alphabet": "ipa", "audio": {"file": file, "sha256": sha256},
            "durationS": duration, "words": out, "silences": silences}


def check(document: dict) -> None:
    """The invariants of a document; `TimingsError` ``timings.invariant`` with the first one broken."""
    def broken(reason):
        raise TimingsError("timings.invariant", reason=reason)

    errors = schema.validate(document, schema.load_schema("timings"))
    if errors:
        raise TimingsError("timings.invariant", errors=errors, reason="timings.schema.json")
    previous = 0.0
    for word in document["words"]:
        if word["startS"] < previous:
            broken("words out of order at %r" % word["text"])
        previous = word["endS"]
        at = word["startS"]
        for phone in word["phones"]:
            if phone["startS"] != at or phone["endS"] <= phone["startS"]:
                broken("the sounds of %r do not cover it" % word["text"])
            at = phone["endS"]
        if at != word["endS"]:
            broken("the sounds of %r do not cover it" % word["text"])
    at = 0.0
    for span in sorted(document["words"] + document["silences"], key=lambda s: s["startS"]):
        if span["startS"] != at or span["endS"] <= span["startS"]:
            broken("words and silences leave a gap or overlap at %s s" % at)
        at = span["endS"]
    if at != document["durationS"]:
        broken("words and silences end at %s s of %s" % (at, document["durationS"]))


def run(audio, language: str, text: str, should_cancel: Callable[[], bool] = lambda: False, on_wait=None) -> dict:
    """The ``gvoice.timings/1`` document of `audio`, which says `text` in `language`. Raises `GvoiceError`
    (``timings.*``, ``espeak.*``, ``limit.*``), `engine.EngineError` (``engine.low_memory``), `engine.Cancelled` or
    `machine_lock.WaitCancelled`."""
    if language not in LANGUAGES:
        raise TimingsError("timings.language", language=str(language))
    path = Path(audio).expanduser()
    if not path.is_file():
        raise TimingsError("timings.audio_unreadable", path=str(path), reason="not a file")
    before = _sha256(path)
    words = espeak.transcribe(text, language)
    if not words:
        raise TimingsError("timings.no_words")
    item = {"id": "a", "audio": os.path.abspath(path), "words": request(words, language), "min_heard": MIN_HEARD,
            "min_unwritten": MIN_UNWRITTEN, "max_s": MAX_AUDIO_S}
    machine = limits.load_machine()
    with machine_lock.hold(should_cancel, on_wait):
        limits.check_memory(limits.available_memory_mb(), machine)
        timeout_s = recognizer.batch_timeout_s([item])
        argv = recognizer.engine_command(SCRIPT_ENV, SCRIPT, timeout_s, TimingsError, "timings")
        raw = recognizer.run_engine(argv, [item], timeout_s, should_cancel, MemoryWatch(machine), TimingsError,
                                    "timings")
    result = _result(raw, words)
    if _sha256(path) != before:
        raise TimingsError("timings.audio_changed", path=str(path))
    if result.get("error") == "too_long":
        raise TimingsError("timings.too_long", path=str(path), limit=MAX_AUDIO_S)
    if result.get("error"):
        raise TimingsError("timings.audio_unreadable", path=str(path), reason=result["reason"])
    if result["heard"] < MIN_HEARD:
        raise TimingsError("timings.text_mismatch", percent=int(100 * result["heard"]), minimum=int(100 * MIN_HEARD))
    if result["unwritten"] >= MIN_UNWRITTEN:
        raise TimingsError("timings.speech_outside", seconds="%.1f" % result["unwritten_at_s"])
    times = result["words"]
    document = build(language, path.name, before, words, times, result["duration_s"])
    check(document)
    return document


def default_out(audio) -> Path:
    """``<audio>.timings.json``, with its extension: the WAV and the MP3 of a take do not share it."""
    path = Path(audio).expanduser()
    return path.with_name(path.name + ".timings.json")


def dumps(document: dict) -> bytes:
    return (json.dumps(document, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
