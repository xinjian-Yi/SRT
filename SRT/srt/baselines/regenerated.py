"""Regenerated tests (2x2 persistence study): tests are synthesized fresh for every proposal
instead of persisting between refreshes.

suite_size 4 = budget-matched, 8 = uncapped; `repair` toggles the repair loop;
`condition='candidate'` lets the synthesizer see the edit it will grade.
"""
from __future__ import annotations

from ..core.types import Decision, Operation
from ..srt.controller import Controller, ControllerConfig
from ..srt.maintenance import VersionView
from ..srt.suite_store import SuiteStore
from .base import Admission


class Regenerated(Admission):
    name = "regenerated"

    def __init__(self, env, executor, synthesizer, *, suite_size: int = 4, repair: bool = True,
                 condition: str = "history", judge=None, cfg: ControllerConfig | None = None):
        super().__init__(env)
        self.executor = executor
        self.synthesizer = synthesizer
        self.suite_size = suite_size
        self.condition = condition
        self.judge = judge
        base = cfg or ControllerConfig()
        self.cfg = ControllerConfig(beta=base.beta, repair_budget=base.repair_budget if repair else 0,
                                    repair_feedback=base.repair_feedback, predicate_retirement=False,
                                    use_severity=base.use_severity)

    def admit(self, proposal, library, *, round=0, inspiring_trajs=None, gold_by_task=None):
        if proposal.op == Operation.ADD:
            return self.decide(proposal, library, Decision.ADMIT_DIRECT)
        store = SuiteStore()
        cond = proposal.new_skills[0] if self.condition == "candidate" and proposal.new_skills else None
        for sid in proposal.targets:
            skill, buf = library.get(sid), self.env.buffers.get(sid)
            if skill is None or buf is None:
                continue
            for p in self.synthesizer.synthesize(skill, VersionView(buf, skill), round=round,
                                                 suite_size=self.suite_size, condition_on=cond,
                                                 nonce=("regen", proposal.proposal_id)):
                store.add(p)
        ctrl = Controller(executor=self.executor, suites=store, client=self.env.client,
                          proposer_model=self.env.proposer_model, judge=self.judge, cfg=self.cfg,
                          synthesizer=self.synthesizer, buffers=self.env.buffers, seed=self.env.seed)
        return ctrl.admit(proposal, library, round=round, inspiring_trajs=inspiring_trajs)
