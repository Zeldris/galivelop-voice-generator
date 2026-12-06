"""Compare the phonemes a text should have with the ones a recogniser heard (0.5.0, step P7). Only warns.

`audit_chunk(rules, expected, heard)` aligns the two sequences (edit distance where the classes merged by the rules
count as equal) and returns one `Finding` per difference: `rule` when a rule of `gvoice.phonetics` expects the missing
phoneme and lists the heard one among its typical errors, `doubt` when that rule is not confirmed, `diff` when no rule
explains it. Nothing here decides a take: the audit reports, the person listens.

`expected` is a list of phoneme tokens; `heard` a list of `(phoneme, start_s, end_s)`. How the expected phonemes are
produced (Cotovía, espeak-ng) and how the recogniser writes them are mapped to IPA before they reach this module.
"""
from __future__ import annotations

from dataclasses import dataclass

from .phonetics import RuleSet


@dataclass(frozen=True)
class Finding:
    kind: str            # "rule" | "doubt" | "diff"
    op: str              # "sub" | "del" | "ins"
    expected: str | None
    heard: str | None
    at_s: float | None   # second of the heard phoneme (for a deletion, where it should have been)
    rules: tuple = ()    # ids of the rules that explain it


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
            same = rs.same(expected[i - 1], heard[j - 1][0])
            cost[i][j] = min(cost[i - 1][j - 1] + (0 if same else 1), cost[i - 1][j] + 1, cost[i][j - 1] + 1)
    ops, i, j = [], n, m
    while i or j:
        if i and j and cost[i][j] == cost[i - 1][j - 1] + (0 if rs.same(expected[i - 1], heard[j - 1][0]) else 1):
            ops.append(("match" if rs.same(expected[i - 1], heard[j - 1][0]) else "sub", i - 1, j - 1))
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


def audit_chunk(rs: RuleSet, expected: list, heard: list) -> list:
    out = []
    for op, i, j in align(rs, expected, heard):
        if op == "match":
            continue
        exp = expected[i] if op in ("sub", "del") else None
        got = heard[j][0] if op in ("sub", "ins") else None
        at = heard[j][1] if j < len(heard) else (heard[-1][2] if heard else None)
        why = _explain(rs, exp, got) if op == "sub" else []
        kind = "diff" if not why else ("rule" if any(r["confirmed"] for r in why) else "doubt")
        out.append(Finding(kind, op, exp, got, at, tuple(r["id"] for r in why)))
    return out


def audit(rs: RuleSet, chunks: dict) -> dict:
    """`{key: (expected, heard)}` → `{key: [Finding]}`, leaving out the chunks with no difference."""
    res = {k: audit_chunk(rs, e, h) for k, (e, h) in chunks.items()}
    return {k: v for k, v in res.items() if v}
