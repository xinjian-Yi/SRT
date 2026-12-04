"""Maintenance tests: schedules, accepted-version gate, conflicts, append-only."""
from srt.core.library import SkillLibrary
from srt.core.types import AssertionType, Predicate, PredicateStatus, Severity, Skill, ToolCall, Trajectory
from srt.srt.maintenance import MaintenanceManager
from srt.srt.suite_store import SuiteStore


class Exec:
    def __init__(self, answer="4"):
        self.answer = answer

    def run_many(self, preds, **kw):
        return [Trajectory(task_id="x", task_prompt=p.input, category="c", trace=[ToolCall("t", {}, "")],
                           final_answer=self.answer) for p in preds]


class Synth:
    def __init__(self, expected="4"):
        self.expected = expected
        self.calls = 0

    def synthesize(self, skill, buf, *, round=0, suite_size=8, **kw):
        self.calls += 1
        return [Predicate(skill_id=skill.skill_id, input=f"q{round}", assertion_type=AssertionType.OUTCOME,
                          spec={"kind": "answer_exact", "expected": self.expected}, severity=Severity.CRITICAL,
                          v_created=skill.version, cluster_id="c")]


class Buf:
    items = [Trajectory(task_id="t", task_prompt="q", category="c", trace=[], final_answer="4", reward=1.0,
                        skill_versions={"sk1": 0})]

    def successes(self):
        return list(self.items)

    def failures(self):
        return []

    def __len__(self):
        return 1


def mgr(strategy="periodic", answer="4", expected="4", period=50):
    suites = SuiteStore()
    lib = SkillLibrary([Skill("sk1", "d", "r")])
    m = MaintenanceManager(strategy=strategy, period=period, synthesizer=Synth(expected), executor=Exec(answer),
                           suites=suites, buffers={"sk1": Buf()}, workers=1)
    return m, lib, suites


def P(exp, sev=Severity.CRITICAL, v=0, inp="q"):
    return Predicate(skill_id="sk1", input=inp, assertion_type=AssertionType.OUTCOME,
                     spec={"kind": "answer_exact", "expected": exp}, severity=sev, v_created=v, cluster_id="c")


def test_schedules():
    m, _, _ = mgr("periodic", period=50)
    assert [m.due(r) for r in (0, 49, 50, 51, 100)] == [False, False, True, False, True]
    assert not mgr("fixed")[0].due(50)
    e = mgr("every_update")[0]
    assert not e.due(3, changed=False) and e.due(3, changed=True)


def test_bootstrap_creates_suite():
    m, lib, s = mgr()
    m.bootstrap(lib)
    assert len(s.active("sk1")) == 1


def test_gate_rejects_predicates_the_accepted_version_fails():
    m, lib, s = mgr(answer="5", expected="4")
    m.bootstrap(lib)
    assert s.active("sk1") == [] and m.events["rejected_gate"] == 1


def test_periodic_refresh_replaces_old_predicates():
    m, lib, s = mgr()
    m.bootstrap(lib, 0)
    first = s.active("sk1")[0]
    m.refresh(lib, 50)
    assert first.status == PredicateStatus.REPLACED
    assert len(s.active("sk1")) == 1 and s.active("sk1")[0].input == "q50"


def test_append_only_keeps_old_predicates():
    m, lib, s = mgr("append_only")
    m.bootstrap(lib, 0)
    m.refresh(lib, 50)
    assert len(s.active("sk1")) == 2
    assert not [p for p in s.get("sk1").predicates if p.status == PredicateStatus.REPLACED]


def test_conflict_resolution_order():
    m, _, _ = mgr()
    assert [p.severity for p in m._resolve_conflicts([P("X"), P("Y", Severity.WARN)])] == [Severity.CRITICAL]
    assert [p.v_created for p in m._resolve_conflicts([P("X", v=0), P("Y", v=1)])] == [1]
    a, b = P("X"), P("Y")
    assert m._resolve_conflicts([a, b]) == []
    assert a.status == b.status == PredicateStatus.SUSPENDED


def test_no_conflict_on_different_inputs():
    m, _, _ = mgr()
    assert len(m._resolve_conflicts([P("X", inp="q1"), P("Y", inp="q2")])) == 2
