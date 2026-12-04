"""Controller: verdicts -> commit / repair / reject.

    s' <- Phi(s, new experience)
    for j = 0..K:
        verdicts <- phi_l(trace of s' on t_l*) for every active predicate
        F <- failing;  F_crit <- failing with severity = critical
        if F empty:                commit s'
        elif |F_crit| / L > beta:  reject, retain s
        elif j < K:                s' <- Phi(s', typed feedback on F); the suite stays frozen
    reject, retain s

Operation contracts: edit -> R_k; merge -> R_a u R_b (run through normal retrieval on the
merged library); delete -> R_k must keep passing with the remaining library;
add -> admitted directly, its suite is synthesized at the next refresh.

Predicate retirement: if a candidate's answer equals the gold label of the predicate's
source task but contradicts the predicate, the predicate is retired instead of blocking
the fix.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from ..core.types import (AssertionType, Decision, Operation, Predicate, PredicateStatus, Proposal,
                          Severity, Skill, Trajectory, Verdict)
from ..llm.client import LLMClient
from ..llm.judge import equivalent_text
from ..prompts import load as load_prompt
from .executor import Executor
from .predicates import evaluate, expected_answer, is_outcome
from .suite_store import SuiteStore

log = logging.getLogger(__name__)


@dataclass
class ControllerConfig:
    beta: float = 0.5
    repair_budget: int = 3
    repair_feedback: str = "full"            # full | predicate_only
    predicate_retirement: bool = True
    use_severity: bool = True
    repair_tests: str = "frozen"             # frozen | regen_history | regen_candidate
    repair_temperature: float = 0.2


@dataclass
class AdmissionResult:
    decision: Decision
    proposal_id: str
    skill_ids: list[str]
    version: int
    attempts: int = 0
    n_tests: int = 0
    verdicts: list[dict] = field(default_factory=list)
    retired: list[str] = field(default_factory=list)
    final_skills: list[Skill] = field(default_factory=list)

    @property
    def admitted(self) -> bool:
        return self.decision.admitted

    def to_dict(self) -> dict:
        return {"decision": self.decision.value, "proposal_id": self.proposal_id,
                "skill_ids": self.skill_ids, "version": self.version, "attempts": self.attempts,
                "n_tests": self.n_tests, "retired": self.retired, "verdicts": self.verdicts}


class Controller:
    def __init__(self, *, executor: Executor, suites: SuiteStore, client: LLMClient, proposer_model: str,
                 judge=None, cfg: ControllerConfig | None = None, synthesizer=None, buffers: dict | None = None,
                 seed: int = 0):
        self.executor = executor
        self.suites = suites
        self.client = client
        self.proposer_model = proposer_model
        self.judge = judge
        self.cfg = cfg or ControllerConfig()
        self.synthesizer = synthesizer
        self.buffers = buffers or {}
        self.seed = seed
        self.repair_full = load_prompt("repair_full")
        self.repair_pred_only = load_prompt("repair_predicate_only")

    # ------------------------------------------------------------------ contracts
    def suite_for(self, proposal: Proposal) -> list[Predicate]:
        if proposal.op == Operation.ADD:
            return []
        if proposal.op == Operation.MERGE:
            return self.suites.union(proposal.targets)
        return list(self.suites.active(proposal.targets[0])) if proposal.targets else []

    # ------------------------------------------------------------------ execution
    def run_suite(self, library, proposal: Proposal, predicates: list[Predicate],
                  round: int) -> tuple[list[Verdict], dict[str, Trajectory]]:
        """Execute the candidate library (S with the proposal applied) on every cached input."""
        candidate_lib = library.apply(proposal)
        trajs = self.executor.run_many(predicates, library=candidate_lib, round=round)
        verdicts = [evaluate(p, t, judge=self.judge) for p, t in zip(predicates, trajs)]
        return verdicts, {p.pid: t for p, t in zip(predicates, trajs)}

    # ------------------------------------------------------------------ admission loop
    def admit(self, proposal: Proposal, library, *, round: int = 0,
              inspiring_trajs: list[Trajectory] | None = None,
              gold_by_task: dict | None = None) -> AdmissionResult:
        ids = [s.skill_id for s in proposal.new_skills] or list(proposal.targets)
        predicates = self.suite_for(proposal)
        if not predicates:
            library.commit(proposal)
            return self._done(proposal, Decision.ADMIT_DIRECT if proposal.op == Operation.ADD else Decision.COMMIT,
                              ids, 0, [], [], round)

        log_v: list[dict] = []
        retired: list[str] = []
        for j in range(self.cfg.repair_budget + 1):
            verdicts, trajs = self.run_suite(library, proposal, predicates, round)
            log_v.extend({"attempt": j, "pid": v.pid, "passed": v.passed, "severity": v.severity.value,
                          "type": v.assertion_type.value, "detail": v.detail[:200]} for v in verdicts)

            if self.cfg.predicate_retirement and gold_by_task:
                newly = self._retire_on_gold(predicates, verdicts, trajs, gold_by_task)
                if newly:
                    retired.extend(newly)
                    keep = [i for i, p in enumerate(predicates) if p.pid not in newly]
                    predicates = [predicates[i] for i in keep]
                    verdicts = [verdicts[i] for i in keep]

            failing = [v for v in verdicts if not v.passed]
            if not failing:
                for p in predicates:
                    p.v_last_pass = max((s.version for s in proposal.new_skills), default=p.v_last_pass)
                library.commit(proposal)
                self.suites.record_commit(ids, max((s.version for s in proposal.new_skills), default=-1), predicates)
                return self._done(proposal, Decision.COMMIT if j == 0 else Decision.COMMIT_REPAIRED,
                                  ids, j, log_v, retired, round, n_tests=len(predicates))

            crit = [v for v in failing if v.severity == Severity.CRITICAL] if self.cfg.use_severity else failing
            if len(crit) / max(len(predicates), 1) > self.cfg.beta:
                return self._done(proposal, Decision.REJECT_IMMEDIATE, ids, j, log_v, retired, round,
                                  n_tests=len(predicates))
            if j == self.cfg.repair_budget or not proposal.new_skills:
                break                                   # budget spent, or a deletion (nothing to repair)
            repaired = self._repair(proposal, failing, predicates, trajs, inspiring_trajs or [], round, j)
            if repaired is None:
                break
            proposal = proposal.with_skills(repaired)
            if self.cfg.repair_tests != "frozen":
                predicates = self._redraw(proposal, predicates, round, j) or predicates
        return self._done(proposal, Decision.REJECT_EXHAUSTED, ids, self.cfg.repair_budget, log_v, retired, round,
                          n_tests=len(predicates))

    # ------------------------------------------------------------------ retirement
    def _retire_on_gold(self, predicates, verdicts, trajs, gold_by_task) -> list[str]:
        out = []
        for p, v in zip(predicates, verdicts):
            if v.passed or not is_outcome(p) or not p.source_task:
                continue
            gold = gold_by_task.get(p.source_task)
            if gold is None:
                continue
            ans = trajs[p.pid].final_answer
            if equivalent_text(gold, ans) and not equivalent_text(gold, expected_answer(p)):
                self.suites.set_status(p.pid, PredicateStatus.RETIRED)
                p.status = PredicateStatus.RETIRED
                out.append(p.pid)
        return out

    # ------------------------------------------------------------------ repair
    def _repair(self, proposal: Proposal, failing: list[Verdict], predicates: list[Predicate],
                trajs: dict[str, Trajectory], inspiring: list[Trajectory], round: int,
                attempt: int) -> list[Skill] | None:
        by_pid = {p.pid: p for p in predicates}
        items = []
        for v in failing:
            p = by_pid[v.pid]
            item = {"test_input": p.input, "assertion_type": v.assertion_type.value, "severity": v.severity.value,
                    "requirement": p.description or _describe(p, hide_answer=self.cfg.repair_feedback != "full"),
                    "observed_answer": trajs[p.pid].final_answer,
                    "observed_tools": trajs[p.pid].tool_sequence(), "violation": v.detail}
            if self.cfg.repair_feedback != "full":
                item["violation"] = "requirement not met"
                item.pop("requirement", None)
                item["requirement"] = _describe(p, hide_answer=True)
            items.append(item)
        reference = ""
        if self.cfg.repair_feedback == "full":
            sources = {p.source_traj for p in predicates if p.pid in {v.pid for v in failing}}
            refs = [t for sid in proposal.targets for t in getattr(self.buffers.get(sid), "items", [])
                    if t.traj_id in sources]
            reference = "\n\n".join(t.render(1500) for t in refs[:3]) or "(not recorded)"
        tpl = self.repair_full if self.cfg.repair_feedback == "full" else self.repair_pred_only
        prompt = tpl.format(candidate="\n\n".join(s.render() for s in proposal.new_skills),
                            motivating="\n\n".join(t.render(1200) for t in inspiring[-3:]) or "(none)",
                            failures=json.dumps(items, indent=2, ensure_ascii=False), reference=reference)
        try:
            data = self.client.json(self.proposer_model, [{"role": "user", "content": prompt}], stage="repair",
                                    temperature=self.cfg.repair_temperature,
                                    cache_key={"seed": self.seed, "repair": proposal.proposal_id, "attempt": attempt,
                                               "cand": [s.content_hash() for s in proposal.new_skills]})
        except Exception as e:
            log.warning("repair call failed: %s", e)
            return None
        if isinstance(data, list):
            data = data[0] if data else {}
        if not isinstance(data, dict):
            return None
        out = []
        for s in proposal.new_skills:
            out.append(s.bumped(description=str(data.get("description") or s.description),
                                recipe=str(data.get("recipe") or s.recipe),
                                triggers=list(data.get("triggers") or s.triggers),
                                dependencies=list(data.get("dependencies") or s.dependencies)))
        return out

    def _redraw(self, proposal: Proposal, predicates: list[Predicate], round: int, attempt: int) -> list[Predicate]:
        """Ablation only: re-synthesize tests during repair instead of keeping the suite frozen."""
        if self.synthesizer is None or not proposal.targets:
            return []
        sid = proposal.targets[0]
        buf = self.buffers.get(sid)
        base = proposal.new_skills[0] if proposal.new_skills else None
        if buf is None or base is None:
            return []
        cond = base if self.cfg.repair_tests == "regen_candidate" else None
        return self.synthesizer.synthesize(base, buf, round=round, suite_size=len(predicates),
                                           condition_on=cond, nonce=(proposal.proposal_id, attempt))

    # ------------------------------------------------------------------ bookkeeping
    def _done(self, proposal: Proposal, decision: Decision, ids: list[str], attempts: int,
              verdicts: list[dict], retired: list[str], round: int, n_tests: int = 0) -> AdmissionResult:
        version = max((s.version for s in proposal.new_skills), default=-1) if decision.admitted else -1
        res = AdmissionResult(decision, proposal.proposal_id, ids, version, attempts=attempts, n_tests=n_tests,
                              verdicts=verdicts, retired=retired, final_skills=list(proposal.new_skills))
        self.suites.record_decision({"round": round, "proposal_id": proposal.proposal_id, "op": proposal.op.value,
                                     "targets": proposal.targets, "decision": decision.value, "attempts": attempts,
                                     "n_tests": n_tests, "retired": retired,
                                     "predicates": sorted({v["pid"] for v in verdicts})})
        return res


def _describe(p: Predicate, hide_answer: bool) -> str:
    s = dict(p.spec)
    if hide_answer and "expected" in s:
        s["expected"] = "<withheld>"
    return f"{p.assertion_type.value}: {json.dumps(s, ensure_ascii=False)}"
