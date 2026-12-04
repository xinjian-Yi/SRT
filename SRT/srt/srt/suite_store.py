"""Persistent, versioned suites R_k and their provenance.

Every predicate keeps the record
    <id, skill, v_created, (t*, phi, kappa), source_traj, v_last_pass, status>
and every commit appends the suite that admitted it to the skill's version tag so
that any decision can be replayed against the exact predicates that produced it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from ..core.types import Predicate, PredicateStatus, Severity


@dataclass
class Suite:
    skill_id: str
    predicates: list[Predicate] = field(default_factory=list)

    def active(self) -> list[Predicate]:
        return [p for p in self.predicates if p.status == PredicateStatus.ACTIVE]

    def critical(self) -> list[Predicate]:
        return [p for p in self.active() if p.severity == Severity.CRITICAL]

    def __len__(self) -> int:
        return len(self.active())

    def to_dict(self) -> dict:
        return {"skill_id": self.skill_id, "predicates": [p.to_dict() for p in self.predicates]}

    @staticmethod
    def from_dict(d: dict) -> "Suite":
        return Suite(d["skill_id"], [Predicate.from_dict(p) for p in d.get("predicates", [])])


class SuiteStore:
    def __init__(self):
        self.suites: dict[str, Suite] = {}
        self.lineage: dict[str, dict[int, list[str]]] = {}  # skill -> version -> predicate ids
        self.decisions: list[dict] = []                      # replayable admission log

    # ------------------------------------------------------------------ access
    def get(self, skill_id: str) -> Suite:
        return self.suites.setdefault(skill_id, Suite(skill_id))

    def active(self, skill_id: str) -> list[Predicate]:
        s = self.suites.get(skill_id)
        return s.active() if s else []

    def union(self, skill_ids: list[str]) -> list[Predicate]:
        seen, out = set(), []
        for sid in skill_ids:
            for p in self.active(sid):
                if p.pid not in seen:
                    seen.add(p.pid)
                    out.append(p)
        return out

    def find(self, pid: str) -> Predicate | None:
        for s in self.suites.values():
            for p in s.predicates:
                if p.pid == pid:
                    return p
        return None

    def has(self, skill_id: str) -> bool:
        s = self.suites.get(skill_id)
        return bool(s and s.active())

    # ------------------------------------------------------------------ mutation
    def add(self, pred: Predicate) -> None:
        self.get(pred.skill_id).predicates.append(pred)

    def set_status(self, pid: str, status: PredicateStatus) -> Predicate | None:
        p = self.find(pid)
        if p is not None:
            p.status = status
        return p

    def record_commit(self, skill_ids: list[str], version: int, predicates: list[Predicate]) -> None:
        for sid in skill_ids:
            self.lineage.setdefault(sid, {})[version] = [p.pid for p in predicates]

    def record_decision(self, entry: dict) -> None:
        self.decisions.append(entry)

    def replace_suite(self, skill_id: str, new_predicates: list[Predicate],
                      carry_critical: bool = False) -> dict[str, int]:
        """Periodic re-synthesis: predicates not re-selected become `replaced`."""
        suite = self.get(skill_id)
        kept: list[Predicate] = []
        if carry_critical:
            new_inputs = {(p.input, p.spec.get("kind")) for p in new_predicates}
            for p in suite.predicates:
                if p.status == PredicateStatus.ACTIVE and p.severity == Severity.CRITICAL \
                        and (p.input, p.spec.get("kind")) not in new_inputs:
                    kept.append(p)
        stats = {"replaced": 0, "kept_critical": len(kept), "added": len(new_predicates)}
        kept_ids = {p.pid for p in kept}
        for p in suite.predicates:
            if p.status == PredicateStatus.ACTIVE and p.pid not in kept_ids:
                p.status = PredicateStatus.REPLACED
                stats["replaced"] += 1
        suite.predicates.extend(new_predicates)
        return stats

    def append_suite(self, skill_id: str, new_predicates: list[Predicate]) -> dict[str, int]:
        """Append-only maintenance: never replace, never retire."""
        suite = self.get(skill_id)
        existing = {(p.input, json.dumps(p.spec, sort_keys=True, default=str)) for p in suite.predicates
                    if p.status == PredicateStatus.ACTIVE}
        added = 0
        for p in new_predicates:
            key = (p.input, json.dumps(p.spec, sort_keys=True, default=str))
            if key in existing:
                continue
            existing.add(key)
            suite.predicates.append(p)
            added += 1
        return {"added": added, "replaced": 0}

    def drop_skill(self, skill_id: str) -> None:
        for p in self.get(skill_id).predicates:
            if p.status == PredicateStatus.ACTIVE:
                p.status = PredicateStatus.RETIRED

    # ------------------------------------------------------------------ io
    def to_dict(self) -> dict:
        return {
            "suites": [s.to_dict() for s in self.suites.values()],
            "lineage": {k: {str(v): ids for v, ids in m.items()} for k, m in self.lineage.items()},
            "decisions": self.decisions,
        }

    @staticmethod
    def from_dict(d: dict) -> "SuiteStore":
        st = SuiteStore()
        for sd in d.get("suites", []):
            suite = Suite.from_dict(sd)
            st.suites[suite.skill_id] = suite
        st.lineage = {k: {int(v): ids for v, ids in m.items()}
                      for k, m in d.get("lineage", {}).items()}
        st.decisions = list(d.get("decisions", []))
        return st
