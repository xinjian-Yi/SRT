"""Predicate semantics phi: trajectory -> {0, 1}.

outcome   answer_exact | answer_set | answer_numeric | answer_semantic
trace     trace_tool_order | trace_must_call | trace_must_not_call | trace_arg
negative  negative_contains | negative_regex | trace_must_not_call (shared)

Every kind except `answer_semantic` is program-decidable; `answer_semantic` uses the
five-vote judge.
"""
from __future__ import annotations

import re
from typing import Any

from ..core.types import AssertionType, Predicate, Trajectory, Verdict
from ..llm.judge import equivalent_text, normalize_answer

OUTCOME_KINDS = {"answer_exact", "answer_set", "answer_numeric", "answer_semantic"}
TRACE_KINDS = {"trace_tool_order", "trace_must_call", "trace_must_not_call", "trace_arg"}
NEGATIVE_KINDS = {"negative_contains", "negative_regex"}
ALL_KINDS = OUTCOME_KINDS | TRACE_KINDS | NEGATIVE_KINDS

KIND_TO_FAMILY = {
    **{k: AssertionType.OUTCOME for k in OUTCOME_KINDS},
    **{k: AssertionType.TRACE for k in TRACE_KINDS},
    **{k: AssertionType.NEGATIVE for k in NEGATIVE_KINDS},
}


def is_deterministic(pred: Predicate) -> bool:
    return pred.spec.get("kind") in ALL_KINDS - {"answer_semantic"}


def is_outcome(pred: Predicate) -> bool:
    return pred.spec.get("kind") in OUTCOME_KINDS


def family_of(spec: dict, label: str | None = None) -> AssertionType:
    """`trace_must_not_call` is a negative predicate when the synthesizer labels it so."""
    kind = spec.get("kind")
    if kind == "trace_must_not_call" and label == AssertionType.NEGATIVE.value:
        return AssertionType.NEGATIVE
    return KIND_TO_FAMILY[kind]


def normalize_predicate(raw: Any) -> dict:
    """Canonicalise a synthesizer predicate spec; raises ValueError if unusable."""
    if not isinstance(raw, dict):
        raise ValueError("predicate must be an object")
    spec = dict(raw)
    kind = spec.get("kind")
    if kind not in ALL_KINDS:
        raise ValueError(f"unknown predicate kind: {kind!r}")
    if kind in ("answer_exact", "answer_semantic") and not str(spec.get("expected", "")).strip():
        raise ValueError("empty expected answer")
    if kind == "answer_set":
        exp = spec.get("expected")
        if not isinstance(exp, list):
            exp = [s for s in re.split(r"\s*[;,|]\s*", str(exp)) if s]
        spec["expected"] = [str(x) for x in exp]
        if not spec["expected"]:
            raise ValueError("empty expected set")
    if kind == "answer_numeric":
        spec["expected"] = float(str(spec.get("expected")).replace(",", ""))
        spec["tol"] = float(spec.get("tol", 1e-6))
    if kind == "trace_must_call":
        spec["min_count"] = int(spec.get("min_count", 1))
    if kind in ("trace_must_call", "trace_must_not_call", "trace_arg") and not spec.get("tool"):
        raise ValueError("trace predicate without tool")
    if kind == "trace_tool_order" and not (spec.get("before") and spec.get("after")):
        raise ValueError("tool order needs before/after")
    if kind == "negative_regex":
        re.compile(spec.get("pattern", ""))
    if kind == "negative_contains" and not str(spec.get("substring", "")).strip():
        raise ValueError("empty substring")
    return spec


# ---------------------------------------------------------------------------
def _num(s: Any) -> float | None:
    if isinstance(s, (int, float)):
        return float(s)
    m = re.search(r"-?\d[\d,]*\.?\d*", str(s))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def _split_set(s: str) -> set[str]:
    return {normalize_answer(x) for x in re.split(r"\s*[;,|\n]\s*", str(s)) if x.strip()}


def _count(traj: Trajectory, tool: str) -> int:
    return sum(1 for c in traj.trace if c.tool == tool)


def check(spec: dict, traj: Trajectory) -> tuple[bool, str]:
    """Deterministic check of one spec; returns (passed, detail)."""
    kind = spec.get("kind")
    ans = traj.final_answer
    if kind == "answer_exact":
        exp = str(spec.get("expected", ""))
        return normalize_answer(ans) == normalize_answer(exp), f"expected {exp!r}"
    if kind == "answer_set":
        exp = {normalize_answer(x) for x in spec.get("expected", [])}
        return bool(exp) and exp <= _split_set(ans), f"expected to contain {sorted(exp)}"
    if kind == "answer_numeric":
        exp, tol, got = float(spec["expected"]), float(spec.get("tol", 1e-6)), _num(ans)
        return got is not None and abs(got - exp) <= tol, f"expected {exp} +/- {tol}, got {got}"
    if kind == "trace_tool_order":
        seq = traj.tool_sequence()
        b, a = spec.get("before"), spec.get("after")
        ok = b in seq and a in seq and seq.index(b) < max(i for i, t in enumerate(seq) if t == a)
        return ok, f"{b} must precede {a}; trace={seq}"
    if kind == "trace_must_call":
        n = _count(traj, spec["tool"])
        return n >= int(spec.get("min_count", 1)), f"{spec['tool']} called {n}x"
    if kind == "trace_must_not_call":
        n = _count(traj, spec["tool"])
        return n == 0, f"{spec['tool']} called {n}x (must be 0)"
    if kind == "trace_arg":
        vals = [_num(c.args.get(spec.get("arg"))) for c in traj.trace if c.tool == spec["tool"]]
        vals = [v for v in vals if v is not None]
        thr = spec.get("ge")
        return bool(vals) and (thr is None or max(vals) >= float(thr)), f"{spec['tool']}.{spec.get('arg')}={vals}, ge {thr}"
    if kind == "negative_contains":
        sub = str(spec.get("substring", ""))
        return sub.lower() not in ans.lower(), f"must not contain {sub!r}"
    if kind == "negative_regex":
        pat = spec.get("pattern", "")
        return re.search(pat, ans, re.I) is None, f"must not match /{pat}/"
    raise ValueError(f"not a deterministic kind: {kind!r}")


def evaluate(pred: Predicate, traj: Trajectory, judge=None) -> Verdict:
    spec = pred.spec
    if spec.get("kind") == "answer_semantic":
        exp = str(spec.get("expected", ""))
        if judge is None:
            ok, votes = equivalent_text(exp, traj.final_answer), []
        else:
            ok, votes = judge.equivalent(pred.input, exp, traj.final_answer,
                                         allow_order=bool(spec.get("allow_order", True)))
        detail = f"semantically equal to {exp!r}; votes={votes}"
    else:
        ok, detail = check(spec, traj)
    return Verdict(pid=pred.pid, passed=bool(ok), severity=pred.severity,
                   assertion_type=pred.assertion_type, observed=traj.final_answer[:400], detail=detail)


def expected_answer(pred: Predicate) -> str | None:
    if not is_outcome(pred):
        return None
    exp = pred.spec.get("expected")
    return "; ".join(map(str, exp)) if isinstance(exp, list) else str(exp)


def would_conflict(a: Predicate, b: Predicate) -> bool:
    """Mutually exclusive requirements on the same input (checked at refresh)."""
    if a.input != b.input:
        return False
    ka, kb = a.spec.get("kind"), b.spec.get("kind")
    if ka in OUTCOME_KINDS and kb in OUTCOME_KINDS:
        ea, eb = expected_answer(a), expected_answer(b)
        return not equivalent_text(ea, eb)
    if {ka, kb} == {"trace_must_call", "trace_must_not_call"}:
        return a.spec.get("tool") == b.spec.get("tool")
    for x, y in ((a, b), (b, a)):
        if x.spec.get("kind") in OUTCOME_KINDS and y.spec.get("kind") in NEGATIVE_KINDS:
            exp = expected_answer(x) or ""
            if y.spec["kind"] == "negative_contains" and str(y.spec.get("substring", "")).lower() in exp.lower():
                return True
            if y.spec["kind"] == "negative_regex" and re.search(y.spec.get("pattern", "$^"), exp, re.I):
                return True
    return False
