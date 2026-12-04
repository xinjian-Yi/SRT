"""Historical failure-set reject: rerun the raw old tasks the target skill solved and reject
if any of them now fails. No typed assertions, no paraphrases, no repair."""
from __future__ import annotations

from ..core.types import Decision, Operation
from .base import Admission


class FailureSetReject(Admission):
    name = "failure_set"

    def __init__(self, env, n_tasks: int = 8):
        super().__init__(env)
        self.n_tasks = n_tasks

    def admit(self, proposal, library, *, round=0, inspiring_trajs=None, gold_by_task=None):
        if proposal.op == Operation.ADD:
            return self.decide(proposal, library, Decision.ADMIT_DIRECT)
        seen, tasks = set(), []
        for sid in proposal.targets:
            buf = self.env.buffers.get(sid)
            for t in (buf.successes() if buf else []):
                task = self.env.task_lookup(t.task_id)
                if task is not None and task.task_id not in seen:
                    seen.add(task.task_id)
                    tasks.append(task)
        tasks = tasks[-self.n_tasks:]
        if not tasks:
            return self.decide(proposal, library, Decision.COMMIT)
        regress = any(r < 1.0 for r in self.rewards(library.apply(proposal), tasks, round))
        return self.decide(proposal, library, Decision.REJECT_IMMEDIATE if regress else Decision.COMMIT, len(tasks))
