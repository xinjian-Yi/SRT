"""Replay (B = 512): rehearse a sample of stored old tasks before and after the update and
reject updates that lower rehearsal accuracy."""
from __future__ import annotations

from ..core.types import Decision, Operation
from .base import Admission


class Replay(Admission):
    name = "replay"

    def __init__(self, env, budget: int = 512, sample: int = 16, tolerance: float = 0.0):
        super().__init__(env)
        self.pool = env.old_pool[:budget]
        self.sample = sample
        self.tolerance = tolerance

    def admit(self, proposal, library, *, round=0, inspiring_trajs=None, gold_by_task=None):
        if proposal.op == Operation.ADD or not self.pool:
            return self.decide(proposal, library, Decision.ADMIT_DIRECT)
        tasks = self.env.rng.sample(self.pool, min(self.sample, len(self.pool)))
        before = sum(self.rewards(library, tasks, round))
        after = sum(self.rewards(library.apply(proposal), tasks, round))
        ok = after >= before - self.tolerance * len(tasks)
        return self.decide(proposal, library, Decision.COMMIT if ok else Decision.REJECT_IMMEDIATE, len(tasks))
