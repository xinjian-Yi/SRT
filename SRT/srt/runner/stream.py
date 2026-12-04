"""Evolution stream.

Round r: solve new task r with the current library, record the trajectory in the buffers of
the retrieved skills, ask the operator for one proposal, run the admission strategy, and run
suite maintenance when due. Held-out old tasks are evaluated every `eval_every` rounds.

    Erosion = A_ret(round 0) - A_ret(final)      CPI = A_ret + lambda * A_adapt
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from ..core.buffer import make_buffer
from ..eval.metrics import accuracy, cpi, decision_shares
from ..operators.base import OperatorContext
from ..utils.io import pmap

log = logging.getLogger(__name__)


@dataclass
class StreamConfig:
    rounds: int = 1000
    eval_every: int = 50
    lambdas: list = field(default_factory=lambda: [0.25, 0.5, 1.0, 2.0, 4.0])
    cpi_lambda: float = 1.0
    adapt_eval_size: int | None = None
    heldout_eval_size: int | None = None
    recent_window: int = 12
    seed: int = 0
    workers: int = 8


class EvolutionStream:
    def __init__(self, *, library, buffers, policy, operator, admission, verifier, splits, cfg: StreamConfig,
                 logger, maintenance=None, buf_cfg=None, coverage_fn=None, gold_by_task=None):
        self.library = library
        self.buffers = buffers
        self.policy = policy
        self.operator = operator
        self.admission = admission
        self.verifier = verifier
        self.splits = splits
        self.cfg = cfg
        self.logger = logger
        self.maintenance = maintenance
        self.buf_cfg = buf_cfg or {}
        self.coverage_fn = coverage_fn
        self.gold = gold_by_task or {}
        self.admission_seconds = 0.0
        self.maintenance_seconds = 0.0

    # ------------------------------------------------------------------ helpers
    def solve(self, task, rnd: int):
        traj = self.policy.act(task, library=self.library, round=rnd)
        traj.reward = float(self.verifier(task, traj))
        return traj

    def record(self, traj) -> None:
        for sid in traj.retrieved:
            if sid not in self.buffers:
                self.buffers[sid] = make_buffer(self.buf_cfg, self.cfg.seed)
            self.buffers[sid].add(traj)

    def evaluate(self, tasks, rnd: int) -> tuple[float, dict[str, float]]:
        """Accuracy (%) with the frozen retriever; nothing is written to the buffers."""
        rewards = pmap(lambda t: self.solve(t, rnd).reward, tasks, self.cfg.workers)
        return accuracy(rewards), {t.task_id: r for t, r in zip(tasks, rewards)}

    def _eval_point(self, heldout, rnd: int, a0: float | None) -> float:
        a, per_task = self.evaluate(heldout, rnd)
        entry = {"round": rnd, "a_ret": a, "erosion": (a0 - a) if a0 is not None else 0.0,
                 "library_size": len(self.library), "per_task": per_task}
        if self.coverage_fn is not None:
            entry["coverage"] = self.coverage_fn(heldout)
        self.logger.eval(**entry)
        return a

    # ------------------------------------------------------------------ main loop
    def run(self) -> dict:
        c = self.cfg
        heldout = self.splits.heldout[: c.heldout_eval_size] if c.heldout_eval_size else self.splits.heldout
        new = self.splits.new
        if not new or not heldout:
            raise RuntimeError(f"empty split: new={len(new)} heldout={len(heldout)}")
        a0 = self._eval_point(heldout, 0, None)
        recent, decisions = [], []
        t_start = time.time()
        for rnd in range(1, c.rounds + 1):
            task = new[(rnd - 1) % len(new)]
            traj = self.solve(task, rnd)
            self.record(traj)
            recent = (recent + [traj])[-c.recent_window:]
            proposal = self.operator.propose(OperatorContext(self.library, self.buffers, rnd, recent))
            res = None
            if proposal is not None:
                t0 = time.time()
                res = self.admission.admit(proposal, self.library, round=rnd, inspiring_trajs=recent,
                                           gold_by_task=self.gold)
                self.admission_seconds += time.time() - t0
                decisions.append(res.decision.value)
                self.logger.decision({"round": rnd, "op": proposal.op.value, "targets": proposal.targets,
                                      "skills": res.skill_ids, "decision": res.decision.value,
                                      "attempts": res.attempts, "n_tests": res.n_tests, "retired": res.retired})
            if self.maintenance is not None:
                t0 = time.time()
                changed = bool(res and res.admitted)
                if self.maintenance.due(rnd, changed):
                    ids = self.maintenance.skills_to_refresh(self.library, rnd, res.skill_ids if res else [])
                    self.logger.round(round=rnd, refresh=self.maintenance.refresh(self.library, rnd, ids))
                else:
                    missing = self.maintenance.missing(self.library)
                    if missing and rnd % max(1, c.eval_every // 5) == 0:
                        self.maintenance.refresh(self.library, rnd, missing)
                self.maintenance_seconds += time.time() - t0
            self.logger.round(round=rnd, task=task.task_id, reward=traj.reward,
                              op=proposal.op.value if proposal else None,
                              decision=res.decision.value if res else None, library_size=len(self.library))
            if rnd % c.eval_every == 0 or rnd == c.rounds:
                a = self._eval_point(heldout, rnd, a0)
                el = time.time() - t_start
                log.info("[%s] round %d/%d  A_ret=%.1f  erosion=%.1f  lib=%d  %.0fs (eta %.0fs)",
                         self.logger.tag, rnd, c.rounds, a, a0 - a, len(self.library), el,
                         el / rnd * (c.rounds - rnd))
        a_ret = a
        adapt = new[: c.adapt_eval_size] if c.adapt_eval_size else new
        a_adapt, _ = self.evaluate(adapt, c.rounds)
        return {"a_ret0": a0, "a_ret": a_ret, "a_adapt": a_adapt, "erosion": a0 - a_ret,
                "cpi": cpi(a_ret, a_adapt, c.cpi_lambda),
                "cpi_by_lambda": {str(l): cpi(a_ret, a_adapt, l) for l in c.lambdas},
                "decisions": decision_shares(decisions), "n_proposals": len(decisions),
                "library_size": len(self.library),
                "admission_seconds": self.admission_seconds, "maintenance_seconds": self.maintenance_seconds}
