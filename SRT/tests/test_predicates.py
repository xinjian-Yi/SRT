import pytest

from srt.core.types import AssertionType, Predicate, Severity, ToolCall, Trajectory
from srt.srt.predicates import evaluate, is_deterministic, normalize_predicate, would_conflict


def traj(answer="42", tools=()):
    return Trajectory(task_id="t", task_prompt="q", category="c",
                      trace=[ToolCall(tool=t, args={"k": 5}) for t in tools], final_answer=answer)


def pred(spec, inp="x"):
    return Predicate(skill_id="s", input=inp, assertion_type=AssertionType.OUTCOME,
                     spec=normalize_predicate(spec), severity=Severity.CRITICAL, v_created=0)


def ok(spec, t):
    return evaluate(pred(spec), t).passed


def test_answer_exact():
    assert ok({"kind": "answer_exact", "expected": "Paris"}, traj("paris."))
    assert not ok({"kind": "answer_exact", "expected": "Paris"}, traj("London"))


def test_answer_set():
    assert ok({"kind": "answer_set", "expected": ["a", "b"]}, traj("b, a"))
    assert not ok({"kind": "answer_set", "expected": ["a", "b"]}, traj("a"))


def test_answer_numeric():
    assert ok({"kind": "answer_numeric", "expected": "2,602", "tol": 0.5}, traj("2,602"))
    assert not ok({"kind": "answer_numeric", "expected": 2602, "tol": 0.5}, traj("2,700"))


def test_trace_tool_order():
    spec = {"kind": "trace_tool_order", "before": "dedup", "after": "rerank"}
    assert ok(spec, traj(tools=["dedup", "rerank"]))
    assert not ok(spec, traj(tools=["rerank"]))


def test_trace_calls():
    assert ok({"kind": "trace_must_call", "tool": "s", "min_count": 2}, traj(tools=["s", "s"]))
    assert not ok({"kind": "trace_must_call", "tool": "s"}, traj())
    assert not ok({"kind": "trace_must_not_call", "tool": "sh"}, traj(tools=["sh"]))


def test_trace_arg():
    assert ok({"kind": "trace_arg", "tool": "s", "arg": "k", "ge": 5}, traj(tools=["s"]))
    assert not ok({"kind": "trace_arg", "tool": "s", "arg": "k", "ge": 10}, traj(tools=["s"]))


def test_negative():
    assert not ok({"kind": "negative_contains", "substring": "unsupported"}, traj("an Unsupported claim"))
    assert not ok({"kind": "negative_regex", "pattern": r"\d{4}"}, traj("in 1999"))


def test_semantic_without_judge_falls_back():
    assert ok({"kind": "answer_semantic", "expected": "a, b"}, traj("b; a"))
    assert not is_deterministic(pred({"kind": "answer_semantic", "expected": "x"}))


@pytest.mark.parametrize("bad", [{"kind": "nope"}, {"kind": "answer_exact"}, {"kind": "trace_must_call"},
                                 {"kind": "negative_regex", "pattern": "("}, "not a dict"])
def test_normalize_rejects(bad):
    with pytest.raises(Exception):
        normalize_predicate(bad)


def test_conflicts():
    assert would_conflict(pred({"kind": "trace_must_call", "tool": "x"}), pred({"kind": "trace_must_not_call", "tool": "x"}))
    assert would_conflict(pred({"kind": "answer_exact", "expected": "A"}), pred({"kind": "answer_exact", "expected": "B"}))
    assert not would_conflict(pred({"kind": "answer_exact", "expected": "A"}, "q1"),
                              pred({"kind": "answer_exact", "expected": "B"}, "q2"))
