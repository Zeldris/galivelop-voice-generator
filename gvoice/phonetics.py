"""Phonetic rules of a language (0.5.0, step P3): which phonemes a spelling should produce.

Reads `gvoice/phonetics/<language>.json` (schema `phonetics`) and answers, for a text, which rule applies where and
which phonemes are accepted there. It compares nothing: the audit (P7) puts the recogniser's phonemes against these.

- Normal mode merges the classes of `mergedClasses` (open and close e/o in Galician): `same` treats them as equal and
  the rules marked `strictOnly` are left out. Strict mode keeps every phoneme apart and adds those rules.
- Two rules that match the same span (`x` and `x` before a consonant): the later one in the file wins, so a specific
  rule is written after the general one it refines.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from . import schema
from .errors import GvoiceError

_DIR = Path(__file__).resolve().parent / "phonetics"
_LANG = re.compile(r"[a-z]{2,3}")


@dataclass(frozen=True)
class Expectation:
    """A rule that applies to `text[start:end]` of one chunk."""
    rule: str
    start: int
    end: int
    text: str
    expect: tuple
    typical_errors: tuple
    confirmed: bool


class RuleSet:
    def __init__(self, data: dict, strict: bool = False):
        self.language = data["language"]
        self.version = data["version"]
        self.strict = strict
        self.rules = [r for r in data["rules"] if strict or not r.get("strictOnly")]
        self._patterns = [re.compile(r["pattern"]) for r in self.rules]
        self._canon = {}
        if not strict:
            for group in data.get("mergedClasses", []):
                for ph in group:
                    self._canon[ph] = group[0]

    def canon(self, phoneme: str) -> str:
        """The representative of the class of `phoneme` (itself in strict mode or outside any class)."""
        return self._canon.get(phoneme, phoneme)

    def same(self, a: str, b: str) -> bool:
        return self.canon(a) == self.canon(b)

    def accepts(self, rule_expect, heard: str) -> bool:
        """True when `heard` is one of the phonemes a rule expects (merged classes count as one)."""
        return any(self.same(e, heard) for e in rule_expect)

    def expected(self, text: str) -> list:
        """Every place of `text` where a rule applies, in order of position.

        `start`/`end` index the text after NFC and lower-casing (`Expectation.text` is cut from it), which can differ
        from `text` when it came decomposed. Rules that overlap on different spans are all returned."""
        text = unicodedata.normalize("NFC", text).lower()
        found = {}
        for rule, pat in zip(self.rules, self._patterns):
            for m in pat.finditer(text):
                if m.end() == m.start():
                    continue
                found[(m.start(), m.end())] = Expectation(
                    rule["id"], m.start(), m.end(), m.group(0), tuple(rule["expect"]),
                    tuple(rule.get("typicalErrors", ())), bool(rule["confirmed"]))
        return [found[k] for k in sorted(found)]

    def expected_by_chunk(self, chunks: dict) -> dict:
        """`{key: text}` → `{key: [Expectation]}`, leaving out the chunks no rule touches."""
        out = {k: self.expected(t) for k, t in chunks.items()}
        return {k: v for k, v in out.items() if v}


def load_rules(language: str, strict: bool = False) -> RuleSet:
    """The rules of `language` (a code like `gl`); raises `GvoiceError` when missing, unreadable or invalid."""
    if not isinstance(language, str) or not _LANG.fullmatch(language):
        raise GvoiceError("phonetics.bad_language", language=str(language))
    path = _DIR / (language + ".json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GvoiceError("phonetics.missing", language=language)
    except (OSError, ValueError) as exc:
        raise GvoiceError("phonetics.unreadable", language=language, reason=str(exc))
    errors = schema.validate(data, schema.load_schema("phonetics"))
    if errors:
        raise GvoiceError("phonetics.invalid", errors=errors, language=language)
    try:
        return RuleSet(data, strict)
    except re.error as exc:
        raise GvoiceError("phonetics.bad_pattern", language=language, reason=str(exc))
