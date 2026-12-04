"""Suite maintenance: refresh schedule, accepted-version gate, conflict resolution.

Strategies (srt.maintenance): fixed | append_only | periodic (every T rounds) | every_update.

Rules
1. Frozen during a cycle: refresh runs between proposal-repair cycles only.
2. Audited truth source: predicates are synthesized from trajectories of the currently
   accepted skill version, and admitted only if the accepted version passes them.
3. Lineage: predicates not re-selected become REPLACED; conflicting pairs are resolved by
   severity, then by recency of the verified source, otherwise both are SUSPENDED.
"""
from __future__ import annotations

import logging

from ..core.types import Predicate, PredicateStatus, Severity, Skill
from ..utils.io import pmap
from .predicates import evaluate, would_conflict

log = logging.getLogger(__name__)


class VersionView:
    """Buffer view restricted to trajectories produced with the given skill version."""

    def __init__(self, buffer, skill: Skill):
        self._b, self._s = buffer, skill

    def _ok(self, t) -> bool:
        return t.skill_versions.get(self._s.skill_id, self._s.version) == self._s.version

    def successes(self):
        return [t for t in self._b.successes() if self._ok(t)]

    def failures(self):
        return [t for t in self._b.failures() if self._ok(t)]

    def __len__(self) -> int:
        return len(self.successes()) + len(self.failures())


class MaintenanceManager:
    def __init__(self, *, strategy: str, period: int, synthesizer, executor, suites, buffers: dict,
                 judge=None, synth_kwargs: dict | None = None, carry_critical: bool = False,
                 suite_size: int = 8, workers: int = 4):
        if strategy not in ("fixed", "append_only", "periodic", "every_update"):
            raise ValueError(f"unknown maintenance strategy {strategy!r}")
        self.strategy = strategy
        self.period = max(1, int(period))
        self.synthesizer = synthesizer
        self.executor = executor
        self.suites = suites
        self.buffers = buffers
        self.judge = judge
        self.synth_kwargs = synth_kwargs or {}
        self.carry_critical = carry_critical
        self.suite_size = suite_size
        self.workers = workers
        self.min_history = 2          # trajectories needed before a newly added skill gets a suite
        self._attempted: set[str] = set()
        self.events ={k: 0 for k in ("proposed", "rejected_gate", "conflicts", "by_severity", "by_recency",
                                      "suspended", "replaced", "refreshes")}

    # ------------------------------------------------------------------ schedule
    def due(self, round: int, changed: bool = False) -> bool:
        if self.strategy == "fixed":
            return False
        if self.strategy == "every_update":
            return changed
        return round > 0 and round % self.period == 0

    def skills_to_refresh(self, library, round: int, changed_ids: list[str]) -> list[str]:
        if self.strategy == "every_update":
            return [s for s in changed_ids if s in library]
        return library.ids()

    def missing(self, library) -> list[str]:
        """Skills without any active suite (new additions) are synthesized as soon as they
        have history, under every strategy except `fixed` (which only seeds round 0)."""
        if self.strategy == "fixed":
            return []
        out = [s for s in library.ids() if s not in self._attempted and not self.suites.has(s)
               and len(self.buffers.get(s, ())) >= self.min_history]
        return out

    # ------------------------------------------------------------------ refresh
    def bootstrap(self, library, round: int = 0) -> dict:
        return self._refresh(library, library.ids(), round, mode="replace")

    def refresh(self, library, round: int, skill_ids: list[str] | None = None) -> dict:
        mode = "append" if self.strategy == "append_only" else "replace"
        return self._refresh(library, skill_ids if skill_ids is not None else library.ids(), round, mode)

    def _refresh(self, library, skill_ids: list[str], round: int, mode: str) -> dict:
        self.events["refreshes"] += 1
        stats = {"round": round, "skills": 0, "added": 0, "replaced": 0, "gated_out": 0}

        self._attempted.update(skill_ids)

        def one(sid: str):
            skill, buf = library.get(sid), self.buffers.get(sid)
            if skill is None or buf is None:
                return sid, [], 0
            view = VersionView(buf, skill)
            if len(view) == 0:
                return sid, [], 0
            proposed = self.synthesizer.synthesize(skill, view, round=round, suite_size=self.suite_size,
                                                   nonce=("refresh", round), **self.synth_kwargs)
            admitted = self._gate(skill, proposed, library, round)
            return sid, admitted, len(proposed)

        for sid, admitted, n_prop in pmap(one, skill_ids, self.workers):
            self.events["proposed"] += n_prop
            self.events["rejected_gate"] += n_prop - len(admitted)
            stats["gated_out"] += n_prop - len(admitted)
            admitted = self._resolve_conflicts(admitted)
            if not admitted:
                continue
            r = self.suites.append_suite(sid, admitted) if mode == "append" else \
                self.suites.replace_suite(sid, admitted, carry_critical=self.carry_critical)
            self.events["replaced"] += r.get("replaced", 0)
            stats["added"] += r.get("added", 0)
            stats["replaced"] += r.get("replaced", 0)
            stats["skills"] += 1
        return stats

    # ------------------------------------------------------------------ gate
    def _gate(self, skill: Skill, preds: list[Predicate], library, round: int) -> list[Predicate]:
        """Admit a predicate only if the accepted library passes it on its cached input."""
        if not preds:
            return []
        trajs = self.executor.run_many(preds, library=library, round=round)
        out = []
        for p, t in zip(preds, trajs):
            if evaluate(p, t, judge=self.judge).passed:
                p.v_last_pass = skill.version
                out.append(p)
        return out

    # ------------------------------------------------------------------ conflicts
    def _resolve_conflicts(self, preds: list[Predicate]) -> list[Predicate]:
        dead: set[str] = set()
        for i, a in enumerate(preds):
            for b in preds[i + 1:]:
                if a.pid in dead or b.pid in dead or not would_conflict(a, b):
                    continue
                self.events["conflicts"] += 1
                if a.severity != b.severity:
                    loser = b if a.severity == Severity.CRITICAL else a
                    self.events["by_severity"] += 1
                elif a.v_last_pass != b.v_last_pass or a.v_created != b.v_created:
                    loser = a if (a.v_last_pass, a.v_created) < (b.v_last_pass, b.v_created) else b
                    self.events["by_recency"] += 1
                else:
                    loser = None
                if loser is not None:
                    loser.status = PredicateStatus.REPLACED
                    dead.add(loser.pid)
                else:
                    a.status = b.status = PredicateStatus.SUSPENDED
                    dead.update({a.pid, b.pid})
                    self.events["suspended"] += 1
        return [p for p in preds if p.pid not in dead]

    def lifecycle_per_100(self) -> dict:
        n = max(self.events["refreshes"], 1)
        return {k: round(100.0 * v / n, 1) for k, v in self.events.items() if k != "refreshes"}


def make_maintenance(srt_cfg: dict, **kw) -> MaintenanceManager:
    return MaintenanceManager(strategy=srt_cfg.get("maintenance", "periodic"),
                              period=srt_cfg.get("refresh_period", 50),
                              carry_critical=srt_cfg.get("carry_critical", False),
                              suite_size=srt_cfg.get("suite_size", 8), **kw)
