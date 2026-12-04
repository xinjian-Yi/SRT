"""Common interface for every admission strategy. All arms read the same proposal stream;
only `admit` differs."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from ..core.types import Decision, Proposal, Task, Trajectory
from ..srt.controller import AdmissionResult
from ..utils.io import pmap


@dataclass
class Env:
    policy: Any
    client: Any
    buffers: dict
    verifier: Callable[[Task, Trajectory], float]
    old_pool: list = field(default_factory=list)
    task_lookup: Callable[[str], Task | None] = lambda _id: None
    proposer_model: str = ""
    rng: Any = None
    seed: int = 0
    workers: int = 8


class Admission:
    name = "base"

    def __init__(self, env: Env):
        self.env = env

    def admit(self, proposal: Proposal, library, *, round: int = 0, inspiring_trajs=None,
              gold_by_task=None) -> AdmissionResult:
        raise NotImplementedError

    def decide(self, proposal: Proposal, library, decision: Decision, n_tests: int = 0) -> AdmissionResult:
        if decision.admitted:
            library.commit(proposal)
        ids = [s.skill_id for s in proposal.new_skills] or list(proposal.targets)
        ver = max((s.version for s in proposal.new_skills), default=-1) if decision.admitted else -1
        return AdmissionResult(decision, proposal.proposal_id, ids, ver, n_tests=n_tests,
                               final_skills=list(proposal.new_skills))

    def solve(self, library, task: Task, round: int = -1) -> Trajectory:
        traj = self.env.policy.act(task, library=library, round=round)
        traj.reward = float(self.env.verifier(task, traj))
        return traj

    def rewards(self, library, tasks: list[Task], round: int = -1) -> list[float]:
        return pmap(lambda t: self.solve(library, t, round).reward, tasks, self.env.workers)
