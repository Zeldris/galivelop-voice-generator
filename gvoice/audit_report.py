"""The readable report of the phoneme audit, per chunk, with the rule and the second of the audio (0.5.0, step P7).

`build(rules, entries, heard)` takes the entries of one language of the script store (`gvoice.script_store`), whose
``words[].phones`` are the expected phonemes, and what `gvoice.recognizer.recognize` heard of each take, under the same
keys. `render` writes it in es or en. It only warns: nothing here accepts or rejects a take.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import i18n, phoneme_audit
from .phonetics import RuleSet


@dataclass(frozen=True)
class Chunk:
    key: str
    status: str            # "checked" | "no_script" | "no_phonemes" | "nothing_expected" | "nothing_heard"
    findings: tuple = ()   # of (Finding, word as written)
    skipped: tuple = ()    # foreign words left unchecked
    changed: bool = False  # the stored text changed once: the audio may read the one before


def _chunk(rs: RuleSet, key: str, entry, heard: list, exceptions) -> Chunk:
    if entry is None or entry.get("words") is None:
        return Chunk(key, "no_phonemes")
    words = entry["words"]
    expected = [p for w in words for p in w["phones"]]
    if not expected:
        return Chunk(key, "nothing_expected")
    if not heard:  # a single warning, not one per missing phoneme
        return Chunk(key, "nothing_heard")
    ignore, skipped = phoneme_audit.foreign(words, exceptions, rs.language)
    found = phoneme_audit.audit_chunk(rs, expected, phoneme_audit.fold_heard(heard, rs.language), ignore, words)
    written = [w["text"] for w in words for _ in w["phones"]]
    # an extra sound after the last phoneme goes with the last word
    return Chunk(key, "checked", tuple((f, written[min(f.pos, len(written) - 1)]) for f in found), tuple(skipped),
                 "previous" in entry)


def build(rs: RuleSet, entries: dict, heard: dict, exceptions=()) -> list:
    """One `Chunk` per key of `heard` (``{key: [(phoneme, start_s, end_s)]}``), in key order. `entries` is
    ``{key: entry}`` of the script store; `exceptions` adds foreign words to those of the
    language in `phoneme_audit.FOLDINGS`."""
    return [_chunk(rs, key, entries.get(key), heard[key], exceptions) for key in sorted(heard)]


def _line(finding, word: str, lang) -> str:
    at = "?" if finding.at_s is None else "%.2f" % finding.at_s
    why = i18n.t("audit.kind." + finding.kind, lang, rules=", ".join(finding.rules))
    return i18n.t("audit." + finding.op, lang, at=at, word=word, expected=finding.expected, heard=finding.heard,
                  why=why)


def render(chunks: list, lang: str | None = None) -> str:
    """The report as text, one block per chunk."""
    if not chunks:
        return i18n.t("audit.empty", lang)
    lines = [i18n.t("audit.title", lang)]
    for chunk in chunks:
        if chunk.status != "checked":
            lines.append(i18n.t("audit.status." + chunk.status, lang, chunk=chunk.key))
            continue
        head = "audit.chunk" if chunk.findings else "audit.clean"
        lines.append(i18n.t(head, lang, chunk=chunk.key, count=len(chunk.findings)))
        lines.extend(_line(f, word, lang) for f, word in chunk.findings)
        if chunk.skipped:
            lines.append(i18n.t("audit.skipped", lang, words=", ".join(chunk.skipped)))
        if chunk.changed:
            lines.append(i18n.t("audit.changed", lang))
    return "\n".join(lines)
