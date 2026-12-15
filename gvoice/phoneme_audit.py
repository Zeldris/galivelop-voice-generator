"""Compare the phonemes a text should have with the ones a recogniser heard (0.5.0, step P7). Only warns.

`audit_chunk(rules, expected, heard)` aligns the two sequences (edit distance where the classes merged by the rules
count as equal) and returns one `Finding` per difference: `rule` when a rule of `gvoice.phonetics` expects the missing
phoneme and lists the heard one among its typical errors, `doubt` when that rule is not confirmed, `diff` when no rule
explains it. Nothing here decides a take: the audit reports, the person listens.

With the `words` of the expected phonemes, a rule is named only where it applies to the spelling of that word, and its
unit has to lie inside it; a final /ŋ/ heard as /n/ where no rule applies ("un", "non") is how Cotovía writes it.

`expected` is a list of phoneme tokens as `gvoice.cotovia` writes them; `heard` a list of `(phoneme, start_s, end_s)`
as `gvoice.recognizer` returns them, passed through `fold_heard` to bring them to the same symbols (what has to be
folded is in docs/investigacion/2026-12-10-reconocedor-deck.md).

What differs between languages that is not a rule (symbol folding, accepted pairs, splits, foreign words) is in
`FOLDINGS`; the rules are the ones of the `RuleSet` given.

What Cotovía and the rules write differently (docs/investigacion/2026-12-10-cotovia-deck.md) is not a fault: glides
and their vowels are one class (``gü`` comes out as ɡu or ɡw), and a rule unit of several phonemes (``ks``, ``ou``,
``ɡw``) is matched against the same several tokens. `foreign` marks the words Cotovía reads the Galician way.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from . import cotovia
from .phonetics import RuleSet

@dataclass(frozen=True)
class Folding:
    """What tells one language from another in the comparison, apart from its rules."""
    heard: dict = field(default_factory=dict)  # symbol -> the symbols it stands for; a symbol not here comes as it is
    glides: dict = field(default_factory=dict)  # glide -> the vowel of its class
    accepted: frozenset = frozenset()  # (expected, heard) that are no fault
    splits: tuple = ()  # (expected, heard) runs that are no fault
    assimilated: tuple = ()  # (expected, heard, next expected ones): no fault right before one of those
    final_n: tuple | None = None  # (expected, heard) accepted where no rule calls it an error for that spelling
    inventory: frozenset = frozenset()  # symbols of more than one character, to cut the units of the rules
    foreign_words: frozenset = frozenset()  # read the way of the language: what differs there is not reported
    unheard: frozenset = frozenset()  # expected symbols the recogniser does not hear: their deletion is no fault


# words Cotovía (and espeak-ng es) read letter by letter their own way ("GitHub" -> /xitub/)
_FOREIGN = frozenset({"github", "steam"})
# /ɟ/ for ll and y (gl-ll takes both sounds of ll), and the recogniser writes a tap as /r/ in audio the person heard
# as right (2026-12-11); a trill heard as a tap is still reported
_ACCEPTED = frozenset({("ʎ", "ɟ"), ("ʝ", "ɟ"), ("ɾ", "r")})
# heard as right by the person (2026-12-11, ear-notes «generar», «IG»): one point each, not the pair
_ACCEPTED_ES = {("ɾ", "l"), ("x", "ʒ")}
_GLIDES = {"j": "i", "w": "u"}

FOLDINGS = {
    "gl": Folding(
        heard={"ɕ": ("ʃ",), "β": ("b",), "ð": ("d",), "ɣ": ("ɡ",), "g": ("ɡ",), "v": ("b",), "ɹ": ("ɾ",),
               "dʒ": ("ʝ",), "eɪ": ("e", "i"), "aɪ": ("a", "i"), "oɪ": ("o", "i"), "aʊ": ("a", "u"),
               "oʊ": ("o", "u")},
        glides=_GLIDES, accepted=_ACCEPTED,
        # the recogniser splits /ŋ/ in two ("unha" -> u n ɡ a)
        splits=((("ŋ",), ("n", "ɡ")),),
        final_n=("ŋ", "n"),  # Cotovía writes syllable-final "n" as ŋ
        inventory=frozenset(cotovia.IPA.values()) | {"ʝ"}, foreign_words=_FOREIGN),
    # es-ES: the allophones espeak-ng and the recogniser write apart (β ð ɣ ɛ ɔ) are one phoneme, a diphthong is two
    # vowels, and ll said as y is the norm (yeísmo)
    "es": Folding(
        heard={"β": ("b",), "ð": ("d",), "ɣ": ("ɡ",), "g": ("ɡ",), "v": ("b",), "ɛ": ("e",), "ɔ": ("o",),
               "ɕ": ("ʃ",), "dʒ": ("ʝ",), "aɪ": ("a", "i"), "eɪ": ("e", "i"), "oɪ": ("o", "i"), "ɔɪ": ("o", "i"),
               "aʊ": ("a", "u"), "eʊ": ("e", "u"), "oʊ": ("o", "u")},
        glides=_GLIDES, accepted=_ACCEPTED | _ACCEPTED_ES | {("ʎ", "ʝ"), ("ʝ", "ʎ"), ("ʝ", "j"), ("ʎ", "j")},
        assimilated=(("n", "m", frozenset("pbmf")),),  # "un poco", "informe": the "n" takes the lips of what follows
        final_n=("ŋ", "n"),  # the place of an "n" before a velar
        inventory=frozenset({"tʃ"}), foreign_words=_FOREIGN),
    # en-US: its diphthongs are phonemes of their own and j, w, ð, v are not variants of anything; the symbols that
    # join two sounds (r-coloured vowels, əl) are cut so both sides can differ in only one of them. Accepted: the two
    # ways of writing one vowel (ɜ/ɚ, espeak-ng's ᵻ and ɐ), the flapped t of American English and the cot-caught merger
    "en": Folding(
        heard={"g": ("ɡ",), "n̩": ("n",), "l̩": ("l",), "əl": ("ə", "l"), "ɑɹ": ("ɑ", "ɹ"), "ɔɹ": ("ɔ", "ɹ"),
               "oɹ": ("o", "ɹ"), "ɛɹ": ("ɛ", "ɹ"), "ɪɹ": ("ɪ", "ɹ"), "ʊɹ": ("ʊ", "ɹ"), "aɪɚ": ("aɪ", "ɚ"),
               "aɪə": ("aɪ", "ə"), "iə": ("i", "ə")},
        accepted=frozenset({("ɜ", "ɚ"), ("ᵻ", "ɪ"), ("ᵻ", "ə"), ("ɐ", "ə"), ("ə", "ɐ"), ("ɾ", "t"), ("t", "ɾ"),
                            ("ɔ", "ɑ"), ("ɑ", "ɔ")}),
        inventory=frozenset({"tʃ", "dʒ", "aɪ", "eɪ", "oʊ", "aʊ", "ɔɪ"}),
        # the recogniser does not hear an /ɹ/ or an /ɔ/ that the person hears (ear-notes «before one more», «Evaluator»);
        # an /ɹ/ heard as another sound is still reported
        unheard=frozenset({"ɹ", "ɔ"})),
}


def folding(language: str) -> Folding:
    """The tables of `language`; a language without them is compared symbol by symbol."""
    return FOLDINGS.get(language, Folding())


@dataclass(frozen=True)
class Finding:
    kind: str            # "rule" | "doubt" | "diff"
    op: str              # "sub" | "del" | "ins"
    expected: str | None
    heard: str | None
    at_s: float | None   # second of the heard phoneme (for a deletion, where it should have been)
    rules: tuple = ()    # ids of the rules that explain it
    pos: int | None = field(default=None, compare=False)  # index into the expected phonemes


def fold(symbol: str, language: str) -> tuple:
    """The phonemes a symbol of the recogniser or of espeak-ng stands for in `language`."""
    symbol = symbol.replace("\u0329", "")  # the syllabic mark (r̩ n̩ l̩) is cut on both sides
    return folding(language).heard.get(symbol, (symbol,))


def fold_heard(heard: list, language: str = "gl") -> list:
    """The recogniser's `(phoneme, start_s, end_s)` in the symbols of the expected ones; a symbol of two phonemes
    becomes two, both with its times."""
    return [(ph, start, end) for token, start, end in heard for ph in fold(token, language)]


def tokens(unit: str, language: str = "gl") -> tuple:
    """The phonemes of a rule unit (`ks` -> k, s; `tʃ` stays whole)."""
    out, i, inventory = [], 0, folding(language).inventory
    while i < len(unit):
        size = 2 if unit[i:i + 2] in inventory else 1
        out.append(unit[i:i + size])
        i += size
    return tuple(out)


def foreign(words: list, extra=(), language: str = "gl") -> tuple:
    """For `words` (``{"text", "phones"}`` of the script store): the indices of the flattened phonemes that belong to a
    foreign word, and those words as written."""
    known = folding(language).foreign_words | {w.lower() for w in extra}
    indices, found, at = set(), [], 0
    for word in words:
        if word["text"].lower() in known:
            indices.update(range(at, at + len(word["phones"])))
            found.append(word["text"])
        at += len(word["phones"])
    return indices, found


def _same(rs: RuleSet, exp: str, got: str) -> bool:
    tables = folding(rs.language)
    return (exp, got) in tables.accepted or rs.same(tables.glides.get(exp, exp), tables.glides.get(got, got))


def _spelling(words) -> list:
    """``(text, phones, k)`` for each expected phoneme of `words`: the word it is in and its place in it."""
    return [(w["text"], tuple(w["phones"]), k) for w in words for k in range(len(w["phones"]))]


def _applies(rs: RuleSet, rule: dict, spelled: list, i: int, unit: tuple) -> bool:
    """True when `unit`, from the expected phoneme `i`, lies inside one word and `rule` applies to its spelling there.
    Without the words (`spelled` empty) there is nothing to tell them apart."""
    if not spelled:
        return True
    text, phones, k = spelled[i]
    if k + len(unit) > len(phones):
        return False
    hits = [e for e in rs.expected(text) if e.rule == rule["id"]]
    if not hits:
        return False
    letters = unicodedata.normalize("NFC", text).lower()
    spots = [m.start() for m in re.finditer("(?=%s)" % re.escape(hits[0].text), letters)]
    sounds = [at for at in range(len(phones) - len(unit) + 1)
              if all(_same(rs, a, b) for a, b in zip(unit, phones[at:]))]
    if len(spots) != len(sounds) or k not in sounds:  # cannot tell which letters make this sound: the word has the rule
        return True
    return spots[sounds.index(k)] in {e.start for e in hits}


def _units(rs: RuleSet) -> list:
    """`[(expected tokens, heard tokens, rules)]` to align as a whole: the splits (no rules: no fault) and the rule
    errors that take more than one phoneme."""
    units = {}
    for rule in rs.rules:
        for exp in rule["expect"]:
            for err in rule.get("typicalErrors", ()):
                pair = tokens(exp, rs.language), tokens(err, rs.language)
                if len(pair[0]) > 1 or len(pair[1]) > 1:
                    units.setdefault(pair, []).append(rule)
    return [(exp, got, None) for exp, got in folding(rs.language).splits] + [(exp, got, why) for (exp, got), why in units.items()]


def _explain(rs: RuleSet, exp: str, got: str) -> list:
    return [r for r in rs.rules if rs.accepts(r["expect"], exp) and any(rs.same(got, t) for t in r.get("typicalErrors", ()))]


def align(rs: RuleSet, expected: list, heard: list, words=()) -> list:
    """Edit script `[(op, i, j, unit)]` (`match`, `sub`, `del`, `ins`, `unit`; i into expected, j into heard) of least
    cost. `unit` is ``(expected tokens, heard tokens, rules)`` for a `unit` step (rules None: a split, no fault) and
    None for the others."""
    n, m = len(expected), len(heard)
    spelled, units = _spelling(words), _units(rs)

    def same(i: int, j: int) -> bool:
        exp, got = expected[i], heard[j][0]
        if _same(rs, exp, got):
            return True
        if i + 1 < n and any((exp, got) == (a, b) and expected[i + 1] in nexts
                             for a, b, nexts in folding(rs.language).assimilated):
            return True
        return bool(spelled) and (exp, got) == folding(rs.language).final_n and not any(
            _applies(rs, r, spelled, i, (exp,)) for r in _explain(rs, exp, got))

    def steps(i: int, j: int):
        """``(cost, step, i before, j before)`` of the ways into `(i, j)`; the first of the cheapest ones wins."""
        for exp, got, why in units:
            a, b = i - len(exp), j - len(got)
            if a < 0 or b < 0:
                continue
            if not all(_same(rs, x, y) for x, y in zip(exp + got, expected[a:i] + [h[0] for h in heard[b:j]])):
                continue
            if why is None:
                yield cost[a][b], ("unit", a, b, (exp, got, None)), a, b
                continue
            fit = [r for r in why if _applies(rs, r, spelled, a, exp)]
            if fit:
                yield cost[a][b] + 1, ("unit", a, b, (exp, got, fit)), a, b
        if i and j:
            equal = same(i - 1, j - 1)
            op = "match" if equal else "sub"
            yield cost[i - 1][j - 1] + (0 if equal else 1), (op, i - 1, j - 1, None), i - 1, j - 1
        if i:
            yield cost[i - 1][j] + 1, ("del", i - 1, j, None), i - 1, j
        if j:
            yield cost[i][j - 1] + 1, ("ins", i, j - 1, None), i, j - 1

    cost = [[0] * (m + 1) for _ in range(n + 1)]
    back = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i or j:
                best = min(steps(i, j), key=lambda step: step[0])
                cost[i][j], back[i][j] = best[0], best[1:]
    ops, i, j = [], n, m
    while i or j:
        step, i, j = back[i][j]
        ops.append(step)
    return ops[::-1]


def _kind(why) -> str:
    return "diff" if not why else ("rule" if any(r["confirmed"] for r in why) else "doubt")


def audit_chunk(rs: RuleSet, expected: list, heard: list, ignore=frozenset(), words=()) -> list:
    """The differences of `heard` from `expected`; those touching an index of `ignore` (into `expected`) are left
    out. `words` (``{"text", "phones"}`` of the script store, their phones making up `expected`) ties each rule to the
    spelling."""
    spelled, out = _spelling(words), []
    for op, i, j, unit in align(rs, expected, heard, words):
        if op == "match" or (unit and unit[2] is None):  # a split is the same sound
            continue
        if op == "del" and not unit and expected[i] in folding(rs.language).unheard:
            continue
        # a lone extra sound sits between two expected ones: it may belong to either
        touched = (i - 1, i) if op == "ins" else range(i, i + (len(unit[0]) if unit else 1))
        if not ignore.isdisjoint(touched):
            continue
        at = heard[j][1] if j < len(heard) else (heard[-1][2] if heard else None)
        if unit:
            exp, got, why = "".join(unit[0]), "".join(unit[1]), unit[2]
            op = "sub"
        else:
            exp = expected[i] if op in ("sub", "del") else None
            got = heard[j][0] if op in ("sub", "ins") else None
            why = [r for r in _explain(rs, exp, got) if _applies(rs, r, spelled, i, (exp,))] if op == "sub" else []
        out.append(Finding(_kind(why), op, exp, got, at, tuple(r["id"] for r in why), i))
    return out


def audit(rs: RuleSet, chunks: dict) -> dict:
    """`{key: (expected, heard)}` → `{key: [Finding]}`, leaving out the chunks with no difference."""
    res = {k: audit_chunk(rs, e, h) for k, (e, h) in chunks.items()}
    return {k: v for k, v in res.items() if v}
