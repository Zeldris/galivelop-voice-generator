"""Compare the phonemes a text should have with the ones a recogniser heard (0.5.0, step P7). Only warns.

`audit_chunk(rules, expected, heard)` aligns the two sequences (edit distance where the classes merged by the rules
count as equal) and returns one `Finding` per difference: `rule` when a rule of `gvoice.phonetics` expects the missing
phoneme and lists the heard one among its typical errors, `doubt` when that rule is not confirmed, `diff` when no rule
explains it. Nothing here decides a take: the audit reports, the person listens.

`expected` is a list of phoneme tokens as `gvoice.cotovia` writes them; `heard` a list of `(phoneme, start_s, end_s)`
as `gvoice.recognizer` returns them, passed through `fold_heard` to bring them to the same symbols (what has to be
folded is in docs/investigacion/2026-12-10-reconocedor-deck.md).

What Cotovía and the rules write differently (docs/investigacion/2026-12-10-cotovia-deck.md) is not a fault: glides
and their vowels are one class (``gü`` comes out as ɡu or ɡw), and a rule unit of several phonemes (``ks``, ``ou``,
``ɡw``) is matched against the same several tokens. `foreign` marks the words Cotovía reads the Galician way.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import cotovia
from .phonetics import RuleSet

# what the recogniser writes -> what it stands for in Galician; a symbol not here is compared as it comes
HEARD = {"ɕ": ("ʃ",), "β": ("b",), "ð": ("d",), "ɣ": ("ɡ",), "g": ("ɡ",), "v": ("b",), "ɹ": ("ɾ",), "dʒ": ("ʝ",),
         "eɪ": ("e", "i"), "aɪ": ("a", "i"), "oɪ": ("o", "i"), "aʊ": ("a", "u"), "oʊ": ("o", "u")}
GLIDES = {"j": "i", "w": "u"}
# (expected, heard) that are another way to say it: /ɟ/ for ll and y (gl-ll takes both sounds of ll)
ACCEPTED = frozenset({("ʎ", "ɟ"), ("ʝ", "ɟ")})
# (expected, heard) runs that are no fault: the recogniser splits /ŋ/ in two ("unha" -> u n ɡ a)
SPLITS = ((("ŋ",), ("n", "ɡ")),)
INVENTORY = frozenset(cotovia.IPA.values()) | {"ʝ"}
# words Cotovía reads letter by letter the Galician way ("GitHub" -> /xitub/): what differs there is not reported
FOREIGN_WORDS = frozenset({"github", "steam"})


@dataclass(frozen=True)
class Finding:
    kind: str            # "rule" | "doubt" | "diff"
    op: str              # "sub" | "del" | "ins"
    expected: str | None
    heard: str | None
    at_s: float | None   # second of the heard phoneme (for a deletion, where it should have been)
    rules: tuple = ()    # ids of the rules that explain it
    pos: int | None = field(default=None, compare=False)  # index into the expected phonemes


def fold_heard(heard: list) -> list:
    """The recogniser's `(phoneme, start_s, end_s)` in the symbols of the expected ones; a diphthong written as one
    symbol becomes two, both with its times."""
    return [(ph, start, end) for token, start, end in heard for ph in HEARD.get(token, (token,))]


def tokens(unit: str) -> tuple:
    """The phonemes of a rule unit (`ks` -> k, s; `tʃ` stays whole)."""
    out, i = [], 0
    while i < len(unit):
        size = 2 if unit[i:i + 2] in INVENTORY else 1
        out.append(unit[i:i + size])
        i += size
    return tuple(out)


def foreign(words: list, extra=()) -> tuple:
    """For `words` (``{"text", "phones"}`` of the script store): the indices of the flattened phonemes that belong to a
    foreign word, and those words as written."""
    known = FOREIGN_WORDS | {w.lower() for w in extra}
    indices, found, at = set(), [], 0
    for word in words:
        if word["text"].lower() in known:
            indices.update(range(at, at + len(word["phones"])))
            found.append(word["text"])
        at += len(word["phones"])
    return indices, found


def _same(rs: RuleSet, exp: str, got: str) -> bool:
    return (exp, got) in ACCEPTED or rs.same(GLIDES.get(exp, exp), GLIDES.get(got, got))


def align(rs: RuleSet, expected: list, heard: list) -> list:
    """Edit script `[(op, i, j)]` (`match`, `sub`, `del`, `ins`; i into expected, j into heard) of least cost."""
    n, m = len(expected), len(heard)
    cost = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        cost[i][0] = i
    for j in range(1, m + 1):
        cost[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            same = _same(rs, expected[i - 1], heard[j - 1][0])
            cost[i][j] = min(cost[i - 1][j - 1] + (0 if same else 1), cost[i - 1][j] + 1, cost[i][j - 1] + 1)
    ops, i, j = [], n, m
    while i or j:
        same = bool(i and j) and _same(rs, expected[i - 1], heard[j - 1][0])
        if i and j and cost[i][j] == cost[i - 1][j - 1] + (0 if same else 1):
            ops.append(("match" if same else "sub", i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i and cost[i][j] == cost[i - 1][j] + 1:
            ops.append(("del", i - 1, j))
            i -= 1
        else:
            ops.append(("ins", i, j - 1))
            j -= 1
    return ops[::-1]


def _explain(rs: RuleSet, exp: str, got: str) -> list:
    return [r for r in rs.rules if rs.accepts(r["expect"], exp) and any(rs.same(got, t) for t in r.get("typicalErrors", ()))]


def _runs(rs: RuleSet) -> list:
    """`[(expected tokens, heard tokens, rules)]` to look for as a whole: the splits (no rules: no fault) and the rule
    errors that take more than one phoneme."""
    units = {}
    for rule in rs.rules:
        for exp in rule["expect"]:
            for err in rule.get("typicalErrors", ()):
                pair = tokens(exp), tokens(err)
                if len(pair[0]) > 1 or len(pair[1]) > 1:
                    units.setdefault(pair, []).append(rule)
    return [(exp, got, None) for exp, got in SPLITS] + [(exp, got, why) for (exp, got), why in units.items()]


def _run_end(rs: RuleSet, ops: list, start: int, expected: list, heard: list, exp: tuple, got: tuple):
    """The end of the run of `ops` from `start` that says `got` where `exp` was expected and is not all matches, or
    None."""
    seen_exp, seen_got, differs = [], [], False
    for end in range(start, len(ops)):
        op, i, j = ops[end]
        if op != "ins":
            seen_exp.append(expected[i])
        if op != "del":
            seen_got.append(heard[j][0])
        differs = differs or op != "match"
        if len(seen_exp) > len(exp) or len(seen_got) > len(got):
            return None
        if len(seen_exp) == len(exp) and len(seen_got) == len(got):
            pairs = list(zip(exp, seen_exp)) + list(zip(got, seen_got))
            return end + 1 if differs and all(_same(rs, a, b) for a, b in pairs) else None
    return None


def _kind(why) -> str:
    return "diff" if not why else ("rule" if any(r["confirmed"] for r in why) else "doubt")


def audit_chunk(rs: RuleSet, expected: list, heard: list, ignore=frozenset()) -> list:
    """The differences of `heard` from `expected`; those touching an index of `ignore` (into `expected`) are left
    out."""
    ops, runs = align(rs, expected, heard), _runs(rs)
    out, start = [], 0
    while start < len(ops):
        op, i, j = ops[start]
        end, hit = start + 1, None
        for exp, got, why in runs:
            found = _run_end(rs, ops, start, expected, heard, exp, got)
            if found is not None:
                end, hit = found, (exp, got, why)
                break
        run, start = ops[start:end], end
        if hit is None and op == "match":
            continue
        # an extra sound sits between two expected ones: it may belong to either
        touched = {k for o, a, _ in run for k in ((a - 1, a) if o == "ins" else (a,))}
        if touched & ignore:
            continue
        at = heard[j][1] if j < len(heard) else (heard[-1][2] if heard else None)
        if hit is not None:
            exp, got, why = hit
            if why is not None:  # a split is the same sound
                out.append(Finding(_kind(why), "sub", "".join(exp), "".join(got), at, tuple(r["id"] for r in why), i))
            continue
        exp = expected[i] if op in ("sub", "del") else None
        got = heard[j][0] if op in ("sub", "ins") else None
        why = _explain(rs, exp, got) if op == "sub" else []
        out.append(Finding(_kind(why), op, exp, got, at, tuple(r["id"] for r in why), i))
    return out


def audit(rs: RuleSet, chunks: dict) -> dict:
    """`{key: (expected, heard)}` → `{key: [Finding]}`, leaving out the chunks with no difference."""
    res = {k: audit_chunk(rs, e, h) for k, (e, h) in chunks.items()}
    return {k: v for k, v in res.items() if v}
