"""A project's copy of its reading scripts, with their expected phonemes (0.5.0, step P5).

`<data>/projects/<project>/scripts.json` (schema `script-store`), keyed by language and chunk key
`<slug>/<nn-section>`. Every chunk keeps its text with the whitespace normalised; a Galician one also keeps the
phonemes Cotovía expects per word (`words`) and where the rules of `gvoice.phonetics` apply (`expected`, with their
`rulesVersion`). The other languages have no phonemes yet (P9). A chunk whose text changed keeps the one before in
`previous` until the next change, so the audit can see it.

`update` brings the store up to date with the scripts of today and says what differs.
"""
from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from grun import fsutil

from . import cotovia, paths, phonetics, schema
from .errors import GvoiceError

LANGUAGES = ("es", "en", "gl")
PHONETIC = "gl"  # the one language with expected phonemes so far


@dataclass
class Report:
    """What `update` found. Chunks are `(language, key)`; `words` and `no_phonemes` are about Galician keys."""
    new: list = field(default_factory=list)
    changed: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    unchanged: int = 0
    words: dict = field(default_factory=dict)        # {key: [words of a changed chunk that sound different]}
    no_phonemes: list = field(default_factory=list)  # keys of this update stored without phonemes
    reasons: dict = field(default_factory=dict)      # {key: GvoiceError} why
    stored: dict = field(default_factory=dict)       # {language: chunks in the store afterwards}


def store_path(project: str) -> Path:
    return paths.project_data_dir(project) / "scripts.json"


def load(project: str) -> dict:
    """`{language: {key: entry}}` of `project` (empty when it has none); raises `GvoiceError` if the file is
    unreadable or does not match its schema."""
    path = store_path(project)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise GvoiceError("script_store.unreadable", path=str(path), reason=str(exc)) from None
    errors = schema.validate(data, schema.load_schema("script-store"))
    if errors:
        raise GvoiceError("script_store.invalid", errors=errors, path=str(path))
    return data["chunks"]


def _check_chunk(lang, key) -> None:
    pattern = schema.load_schema("common")["$defs"]["key"]["pattern"]
    if lang not in LANGUAGES or len(key) > paths.max_key() or not re.fullmatch(pattern, key):
        raise GvoiceError("script_store.bad_chunk", language=str(lang), key=str(key))


def _words(text: str) -> list:
    return [{"text": w.text, "phones": list(w.phones)} for w in cotovia.transcribe(text)]


def _expected(rules, text: str) -> list:
    return [{"rule": e.rule, "start": e.start, "end": e.end, "text": e.text, "expect": list(e.expect),
             "typicalErrors": list(e.typical_errors), "confirmed": e.confirmed} for e in rules.expected(text)]


def _different(before: list, after: list) -> list:
    """The words of `after` whose phonemes are not in `before` at their place."""
    matcher = difflib.SequenceMatcher(a=[tuple(w["phones"]) for w in before],
                                      b=[tuple(w["phones"]) for w in after], autojunk=False)
    return [w["text"] for tag, _, _, start, end in matcher.get_opcodes() if tag != "equal" for w in after[start:end]]


def update(project: str, texts: dict, pages=None) -> Report:
    """Bring the store of `project` up to date with `texts`, `{(language, key): text}`.

    `texts` is everything the scripts say now: a stored chunk that is not there is removed. With `pages` (slugs, the
    first segment of a key) it is only everything of those pages, and the other pages are left alone. Phonemes are
    computed when the text or the rules version changed, or when they are missing; without Cotovía the text is stored
    all the same and the report names the chunks that lack them."""
    path = store_path(project)
    wanted = {}
    for (lang, key), text in texts.items():
        _check_chunk(lang, key)
        text = " ".join(text.split())
        if text:
            wanted[(lang, key)] = text
    rules = phonetics.load_rules(PHONETIC)
    report = Report()
    with fsutil.lock(path):
        chunks = load(project)
        for lang, entries in chunks.items():
            for key in sorted(entries):
                if (lang, key) not in wanted and (pages is None or key.split("/")[0] in pages):
                    del entries[key]
                    report.removed.append((lang, key))
        for (lang, key), text in sorted(wanted.items()):
            old = chunks.get(lang, {}).get(key)
            same = old is not None and old["text"] == text
            entry = {"text": text, "words": None, "expected": None, "rulesVersion": None}
            if same:
                report.unchanged += 1
                entry.update(old)
            else:
                (report.new if old is None else report.changed).append((lang, key))
                if old is not None:
                    entry["previous"] = old["text"]
            if lang == PHONETIC:
                stale = not same or old["rulesVersion"] != rules.version
                if stale:
                    entry["expected"], entry["rulesVersion"] = _expected(rules, text), rules.version
                if stale or entry["words"] is None:
                    try:
                        entry["words"] = _words(text)
                    except GvoiceError as exc:
                        if not exc.code.startswith("cotovia."):
                            raise
                        # phonemes of the same text stay good: they do not depend on the rules
                        if entry["words"] is None:
                            report.no_phonemes.append(key)
                            report.reasons[key] = exc
                if not same and old is not None and old["words"] is not None and entry["words"] is not None:
                    report.words[key] = _different(old["words"], entry["words"])
            chunks.setdefault(lang, {})[key] = entry
        report.removed.sort()
        report.stored = {lang: len(entries) for lang, entries in sorted(chunks.items()) if entries}
        fsutil.write_json(path, {"version": 1, "chunks": chunks})
    return report
