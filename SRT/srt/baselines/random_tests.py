"""Random control tests: the same number of verifier calls spent on unlearned checks
(random old tasks; reject only if the candidate returns an empty answer)."""
from __future__ import annotations

from ..core.types import Decision, Operation
from .base import Admission


class RandomControl(Admission):
    name = "random_control"

    def __init__(self, env, n_tasks: int = 8):
        super().__init__(env)
        self.n_tasks = n_tasks

    def admit(self, proposal, library, *, round=0, inspiring_trajs=None, gold_by_task=None):
        if proposal.op == Operation.ADD or not self.env.old_pool:
            return self.decide(proposal, library, Decision.ADMIT_DIRECT)
        tasks = self.env.rng.sample(self.env.old_pool, min(self.n_tasks, len(self.env.old_pool)))
        cand = library.apply(proposal)
        empty = any(not self.solve(cand, t, round).final_answer.strip() for t in tasks)
        return self.decide(proposal, library, Decision.REJECT_IMMEDIATE if empty else Decision.COMMIT, len(tasks))
