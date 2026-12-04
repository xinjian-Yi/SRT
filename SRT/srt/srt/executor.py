"""Executor E: run a skill set on a cached test input and return the trace.

A test input t* is a paraphrase of a history task, so it runs in that task's environment
(its DB, its bulletin files, ...). The executor resolves the environment through
`task_lookup(source_task_id)` and only swaps the prompt.
"""
from __future__ import annotations

from typing import Callable

from ..core.types import Predicate, Skill, Task, Trajectory
from ..utils.io import pmap


class Executor:
    def __init__(self, policy, task_lookup: Callable[[str], Task | None] | None = None,
                 workers: int = 8):
        self.policy = policy
        self.task_lookup = task_lookup or (lambda _id: None)
        self.workers = workers

    def task_for(self, pred: Predicate) -> Task:
        base = self.task_lookup(pred.source_task) if pred.source_task else None
        if base is not None:
            return base.with_prompt(pred.input, pred.pid)
        return Task(task_id=pred.pid, benchmark="", category=pred.cluster_id or "test",
                    prompt=pred.input, meta={"cluster": pred.cluster_id})

    def run(self, pred: Predicate, *, skills: list[Skill] | None = None, library=None,
            round: int = -1) -> Trajectory:
        task = self.task_for(pred)
        return self.policy.act(task, skills=skills, library=library, round=round)

    def run_many(self, preds: list[Predicate], *, skills: list[Skill] | None = None, library=None,
                 round: int = -1) -> list[Trajectory]:
        return pmap(lambda p: self.run(p, skills=skills, library=library, round=round), preds, self.workers)
