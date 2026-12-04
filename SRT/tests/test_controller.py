"""Controller tests: every branch of the admission loop, retirement, operation contracts."""
import json

from srt.core.library import SkillLibrary
from srt.core.types import (AssertionType, Decision, Operation, Predicate, PredicateStatus, Proposal, Severity,
                            Skill, ToolCall, Trajectory)
from srt.llm.client import LLMClient, MockLLM
from srt.srt.controller import Controller, ControllerConfig
from srt.srt.executor import Executor
from srt.srt.suite_store import SuiteStore

Q = "what is 2+2"


class FakePolicy:
    """Answer = answers[recipe of the first retrieved skill], else default."""

    def __init__(self, answers=None, default="4"):
        self.answers = answers or {}
        self.default = default
        self.top_k = 3

    def act(self, task, *, skills=None, library=None, round=-1, **kw):
        skills = skills if skills is not None else list(library.skills.values()) if library else []
        ans = self.default
        for s in skills:
            if s.recipe in self.answers:
                ans = self.answers[s.recipe]
                break
        return Trajectory(task_id=task.task_id, task_prompt=task.prompt, category=task.category,
                          trace=[ToolCall("search", {}, "ok")], final_answer=ans,
                          retrieved=[s.skill_id for s in skills])


def sk(sid="sk1", recipe="v0", version=0):
    return Skill(skill_id=sid, description="helper", recipe=recipe, version=version)


def pred(spec, sev=Severity.CRITICAL, sid="sk1", source_task="", typ=AssertionType.OUTCOME):
    return Predicate(skill_id=sid, input=Q, assertion_type=typ, spec=spec, severity=sev, v_created=0,
                     cluster_id="c", source_task=source_task)


def edit(recipe, sid="sk1"):
    return Proposal(op=Operation.EDIT, targets=[sid], new_skills=[sk(sid, recipe, 1)])


def ctrl(suites, policy, responder=None, **cfg):
    client = LLMClient({"retries": 1}, models={"policy": "m"},
                       backend=MockLLM(responder or (lambda m, msgs: "{}")))
    return Controller(executor=Executor(policy, workers=1), suites=suites, client=client, proposer_model="m",
                      cfg=ControllerConfig(**cfg))


def suite(*preds):
    s = SuiteStore()
    for p in preds:
        s.add(p)
    return s


def test_add_admitted_directly():
    lib = SkillLibrary([sk()])
    p = Proposal(op=Operation.ADD, targets=[], new_skills=[sk("sk_new", "x")])
    res = ctrl(SuiteStore(), FakePolicy()).admit(p, lib)
    assert res.decision == Decision.ADMIT_DIRECT and "sk_new" in lib


def test_edit_without_suite_commits():
    lib = SkillLibrary([sk()])
    res = ctrl(SuiteStore(), FakePolicy()).admit(edit("v1"), lib)
    assert res.decision == Decision.COMMIT and lib.get("sk1").recipe == "v1"


def test_all_pass_commits_and_bumps_version():
    lib = SkillLibrary([sk()])
    res = ctrl(suite(pred({"kind": "answer_exact", "expected": "4"})), FakePolicy()).admit(edit("v1"), lib)
    assert res.decision == Decision.COMMIT and lib.get("sk1").version == 1


def test_critical_fraction_above_beta_rejects_and_retains():
    lib = SkillLibrary([sk()])
    s = suite(pred({"kind": "answer_exact", "expected": "4"}), pred({"kind": "answer_exact", "expected": "4"}))
    res = ctrl(s, FakePolicy({"v1": "5"}), beta=0.5).admit(edit("v1"), lib)
    assert res.decision == Decision.REJECT_IMMEDIATE
    assert lib.get("sk1").recipe == "v0"


def test_repair_succeeds_with_frozen_suite():
    lib = SkillLibrary([sk()])
    s = suite(pred({"kind": "answer_exact", "expected": "4"}, sev=Severity.WARN))
    fixed = json.dumps({"description": "d", "recipe": "v1-fixed", "triggers": [], "dependencies": []})
    c = ctrl(s, FakePolicy({"v1": "5", "v1-fixed": "4"}), responder=lambda m, msgs: fixed, beta=0.5, repair_budget=3)
    res = c.admit(edit("v1"), lib)
    assert res.decision == Decision.COMMIT_REPAIRED and res.attempts == 1
    assert lib.get("sk1").recipe == "v1-fixed"


def test_repair_budget_exhausted_rejects():
    lib = SkillLibrary([sk()])
    s = suite(pred({"kind": "answer_exact", "expected": "4"}, sev=Severity.WARN))
    still_bad = json.dumps({"description": "d", "recipe": "v1-bad", "triggers": [], "dependencies": []})
    c = ctrl(s, FakePolicy({"v1": "5", "v1-bad": "5"}), responder=lambda m, msgs: still_bad, beta=1.0,
             repair_budget=2)
    res = c.admit(edit("v1"), lib)
    assert res.decision == Decision.REJECT_EXHAUSTED and lib.get("sk1").recipe == "v0"


def test_no_repair_budget_rejects_on_first_failure():
    lib = SkillLibrary([sk()])
    s = suite(pred({"kind": "answer_exact", "expected": "4"}, sev=Severity.WARN))
    res = ctrl(s, FakePolicy({"v1": "5"}), beta=1.0, repair_budget=0).admit(edit("v1"), lib)
    assert res.decision == Decision.REJECT_EXHAUSTED


def test_without_severity_every_failure_counts_as_critical():
    lib = SkillLibrary([sk()])
    s = suite(pred({"kind": "answer_exact", "expected": "4"}, sev=Severity.WARN))
    res = ctrl(s, FakePolicy({"v1": "5"}), beta=0.5, use_severity=False).admit(edit("v1"), lib)
    assert res.decision == Decision.REJECT_IMMEDIATE


def test_merge_uses_union_of_suites():
    lib = SkillLibrary([sk("a", "ra"), sk("b", "rb")])
    s = suite(pred({"kind": "answer_exact", "expected": "4"}, sid="a"),
              pred({"kind": "answer_exact", "expected": "4"}, sid="b"))
    merged = Proposal(op=Operation.MERGE, targets=["a", "b"], new_skills=[sk("a", "merged", 1)])
    c = ctrl(s, FakePolicy({"merged": "5", "ra": "4", "rb": "4"}))
    assert len(c.suite_for(merged)) == 2
    res = c.admit(merged, lib)
    assert res.decision == Decision.REJECT_IMMEDIATE and "b" in lib


def test_delete_checks_remaining_library():
    lib = SkillLibrary([sk("a", "ra"), sk("b", "rb")])
    s = suite(pred({"kind": "answer_exact", "expected": "4"}, sid="a"))
    delete = Proposal(op=Operation.DELETE, targets=["a"], new_skills=[])
    res = ctrl(s, FakePolicy({"ra": "4", "rb": "5"})).admit(delete, lib)
    assert res.decision == Decision.REJECT_IMMEDIATE and "a" in lib
    res = ctrl(s, FakePolicy({"ra": "4", "rb": "4"})).admit(delete, lib)
    assert res.decision == Decision.COMMIT and "a" not in lib


def test_gold_label_retires_stale_outcome_predicate():
    lib = SkillLibrary([sk()])
    p = pred({"kind": "answer_exact", "expected": "OLD"}, source_task="t1")
    s = suite(p)
    res = ctrl(s, FakePolicy({"v1": "NEW"}), beta=0.5).admit(edit("v1"), lib, gold_by_task={"t1": "NEW"})
    assert p.status == PredicateStatus.RETIRED
    assert res.decision == Decision.COMMIT and res.retired == [p.pid]


def test_retirement_disabled_keeps_predicate():
    lib = SkillLibrary([sk()])
    p = pred({"kind": "answer_exact", "expected": "OLD"}, source_task="t1")
    ctrl(suite(p), FakePolicy({"v1": "NEW"}), predicate_retirement=False).admit(edit("v1"), lib,
                                                                               gold_by_task={"t1": "NEW"})
    assert p.status == PredicateStatus.ACTIVE


def test_predicate_only_feedback_hides_expected_answer():
    lib = SkillLibrary([sk()])
    s = suite(pred({"kind": "answer_exact", "expected": "SECRET"}, sev=Severity.WARN))
    seen = []

    def responder(m, msgs):
        seen.append(msgs[-1]["content"])
        return json.dumps({"recipe": "v2"})

    ctrl(s, FakePolicy({"v1": "x", "v2": "x"}), responder=responder, beta=1.0, repair_budget=1,
         repair_feedback="predicate_only").admit(edit("v1"), lib)
    assert seen and "SECRET" not in seen[0]
