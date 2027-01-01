"""A project's copy of its reading scripts, with their expected phonemes (0.5.0, step P5).

`<data>/projects/<project>/scripts.json` (schema `script-store`), keyed by language and chunk key
`<slug>/<nn-section>`. Every chunk keeps its text with the whitespace normalised, the phonemes expected per word
(`words`: Cotovía for gl, espeak-ng for es and en) and where the rules of `gvoice.phonetics` of its language apply
(`expected`, with their `rulesVersion`). Text is stored in NFC, so `expected` positions
match it, and without soft hyphens, which would hide a word from the rules. A chunk whose text changed keeps in `previous` the text and phonemes it had, until the next change, so the
audit can see it; while a changed text still has no phonemes, `previous` stays the last one that had them.

`update` brings the store up to date with the scripts of today and says what differs.
"""
from __future__ import annotations

import difflib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from grun import fsutil

from . import cotovia, espeak, paths, phonetics, schema
from .errors import GvoiceError

LANGUAGES = ("es", "en", "gl")


@dataclass
class Report:
    """What `update` found. Chunks are `(language, key)`, also as the keys of `words`, `gone_words` and `reasons` and
    in `no_phonemes`. `renumbered` is `(language, old key, new key)`; one whose text differs is in `changed` too."""
    new: list = field(default_factory=list)
    changed: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    renumbered: list = field(default_factory=list)
    skipped: list = field(default_factory=list)      # chunks not stored: their key is not valid
    unchanged: int = 0
    words: dict = field(default_factory=dict)        # {(language, key): [words of a changed chunk that sound different]}
    gone_words: dict = field(default_factory=dict)   # {(language, key): [words of before that are no longer said]}
    no_phonemes: list = field(default_factory=list)  # chunks of this update stored without phonemes
    reasons: dict = field(default_factory=dict)      # {(language, key): GvoiceError} why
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


def _valid_key(lang, key) -> bool:
    """False for a key the store cannot hold; an unknown language is a mistake of the caller and raises."""
    if lang not in LANGUAGES:
        raise GvoiceError("script_store.bad_chunk", language=str(lang), chunk=str(key))
    pattern = schema.load_schema("common")["$defs"]["key"]["pattern"]
    return len(key) <= paths.max_key() and re.fullmatch(pattern, key) is not None


def _split(key: str) -> tuple:
    """`slug/nn-section` as `(slug/, nn, section)`; a key without a position is `(key, None, "")`."""
    m = re.fullmatch(r"(.*/)(\d+)-([^/]+)", key)
    return (m[1], int(m[2]), m[3]) if m else (key, None, "")


def _pair(old: dict, new: dict) -> dict:
    """`{new key: old key}` among the chunks of one page and section name (`{key: text}`). Keys are positions, so the
    same text wins over the same key, and what is left is paired in order."""
    def free(keys, used):
        return sorted(set(keys) - set(used), key=lambda k: (_split(k)[1] or 0, k))

    pairs = {k: k for k in new if old.get(k) == new[k]}
    for key in free(new, pairs):
        match = next((o for o in free(old, pairs.values()) if old[o] == new[key]), None)
        if match is not None:
            pairs[key] = match
    for key in free(new, pairs):
        if key in free(old, pairs.values()):
            pairs[key] = key
    pairs.update(zip(free(new, pairs), free(old, pairs.values())))
    return pairs


def _words(lang: str, text: str) -> list:
    words = cotovia.transcribe(text) if lang == "gl" else espeak.transcribe(text, lang)
    return [{"text": w.text, "phones": list(w.phones)} for w in words]


def _expected(rules, text: str) -> list:
    return [{"rule": e.rule, "start": e.start, "end": e.end, "text": e.text, "expect": list(e.expect),
             "typicalErrors": list(e.typical_errors), "confirmed": e.confirmed} for e in rules.expected(text)]


def _different(before: list, after: list) -> tuple:
    """The words of `after` whose phonemes are not in `before` at their place, and the words of `before` that are
    gone: those deleted, and those a shorter replacement leaves over."""
    matcher = difflib.SequenceMatcher(a=[tuple(w["phones"]) for w in before],
                                      b=[tuple(w["phones"]) for w in after], autojunk=False)
    new, gone = [], []
    for tag, i, j, start, end in matcher.get_opcodes():
        if tag != "equal":
            new += [w["text"] for w in after[start:end]]
            gone += [w["text"] for w in before[i + (end - start):j]]
    return new, gone


def update(project: str, texts: dict, pages=None, keep=()) -> Report:
    """Bring the store of `project` up to date with `texts`, `{(language, key): text}`.

    `texts` is everything the scripts say now: a stored chunk that is not there is removed. With `pages` (slugs, the
    first segment of a key) it is only everything of those pages, and the other pages are left alone. Nothing is
    removed from the pages in `keep` (their scripts could not be read whole). A chunk that moved to another position
    of its page, under the same section name, is renumbered, not removed and new. A chunk with a key that is not valid
    is skipped, and what was stored at its position stays. Phonemes are computed when the text or the rules version
    changed, or when they are missing; without Cotovía or espeak-ng the text is stored all the same and the report names
    the chunks that lack them."""
    path = store_path(project)
    report = Report()
    wanted, held = {}, set()
    for (lang, key), text in texts.items():
        text = " ".join(unicodedata.normalize("NFC", text).replace("\u00ad", "").split())
        if not _valid_key(lang, key):
            report.skipped.append((lang, key))
            held.add((lang,) + _split(key)[:2])
        elif text:
            wanted[(lang, key)] = text
    report.skipped.sort()
    rules = {lang: phonetics.load_rules(lang) for lang in LANGUAGES}

    def in_scope(key):
        page = key.split("/")[0]
        return page not in keep and (pages is None or page in pages)

    with fsutil.lock(path):
        chunks = load(project)
        for lang in sorted(set(chunks) | {code for code, _ in wanted}):
            entries = chunks.setdefault(lang, {})
            before = dict(entries)
            now = {key: text for (code, key), text in wanted.items() if code == lang}
            groups = {}  # {(slug/, section): ({stored key: text}, {new key: text})}
            for side, texts_of in enumerate(({k: e["text"] for k, e in before.items()}, now)):
                for key, text in texts_of.items():
                    if in_scope(key):
                        slug, _, section = _split(key)
                        groups.setdefault((slug, section), ({}, {}))[side][key] = text
            pairs = {}
            for old, new in groups.values():
                pairs.update(_pair(old, new))
            used = set(pairs.values())
            for key in sorted(before):
                if not in_scope(key):
                    continue
                if key not in used:
                    if (lang,) + _split(key)[:2] in held:
                        continue
                    report.removed.append((lang, key))
                del entries[key]
            for key, text in sorted(now.items()):
                source = pairs.get(key) if in_scope(key) else (key if key in before else None)
                moved = source is not None and source != key
                if moved:
                    report.renumbered.append((lang, source, key))
                entries[key] = _entry(report, rules[lang], lang, key, text, before.get(source), moved)
        chunks = {lang: entries for lang, entries in chunks.items() if entries}
        report.stored = {lang: len(entries) for lang, entries in sorted(chunks.items())}
        fsutil.write_json(path, {"version": 1, "chunks": chunks})
    return report


def _entry(report: Report, rules, lang: str, key: str, text: str, old, moved: bool) -> dict:
    """The entry to store for `text`, given the one it had (`old`, or None), noting it in `report`."""
    same = old is not None and old["text"] == text
    entry = {"text": text, "words": None, "expected": None, "rulesVersion": None}
    if same:
        entry.update(old)
        if not moved:
            report.unchanged += 1
    else:
        (report.new if old is None else report.changed).append((lang, key))
        if old is not None:
            kept = old.get("previous")
            # a text that never got phonemes does not push out the last one that had them
            if old["words"] is None and kept is not None and kept["words"] is not None:
                entry["previous"] = kept
            else:
                entry["previous"] = {"text": old["text"], "words": old["words"]}
    stale = not same or old["rulesVersion"] != rules.version
    pending = entry["words"] is None
    if stale:
        entry["expected"], entry["rulesVersion"] = _expected(rules, text), rules.version
    if stale or pending:
        try:
            entry["words"] = _words(lang, text)
        except GvoiceError as exc:
            if not exc.code.startswith(("cotovia.", "espeak.")):
                raise
            # phonemes of the same text stay good: they do not depend on the rules
            if entry["words"] is None:
                report.no_phonemes.append((lang, key))
                report.reasons[(lang, key)] = exc
    before = entry.get("previous", {}).get("words")
    # compared when the text changes, or later, when the phonemes it was waiting for are computed
    if pending and before is not None and entry["words"] is not None:
        report.words[(lang, key)], report.gone_words[(lang, key)] = _different(before, entry["words"])
    return entry
