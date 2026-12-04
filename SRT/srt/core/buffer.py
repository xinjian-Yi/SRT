"""Per-skill trajectory buffer B_k.

Holds up to `size` (default 64) trajectories in which skill s_k was retrieved.
Selection policies: reservoir (default), FIFO, stratified (by success/failure and
category), and k-center (diversity over tool-sequence n-grams).
"""
from __future__ import annotations

import random
from collections import defaultdict

from .types import Trajectory


class TrajectoryBuffer:
    def __init__(self, size: int = 64, policy: str = "reservoir", seed: int = 0):
        self.size = size
        self.policy = policy
        self.rng = random.Random(seed)
        self.items: list[Trajectory] = []
        self.seen = 0  # retrieval-history length (for reservoir sampling)

    def add(self, traj: Trajectory) -> None:
        self.seen += 1
        if len(self.items) < self.size:
            self.items.append(traj)
            return
        if self.policy == "fifo":
            self.items.pop(0)
            self.items.append(traj)
        elif self.policy == "reservoir":
            j = self.rng.randrange(self.seen)
            if j < self.size:
                self.items[j] = traj
        elif self.policy == "stratified":
            self.items.append(traj)
            self.items = _stratified(self.items, self.size, self.rng)
        elif self.policy == "kcenter":
            self.items.append(traj)
            self.items = _kcenter(self.items, self.size)
        else:
            raise ValueError(f"unknown buffer policy {self.policy}")

    def successes(self) -> list[Trajectory]:
        return [t for t in self.items if t.success]

    def failures(self) -> list[Trajectory]:
        return [t for t in self.items if t.reward is not None and not t.success]

    def by_version(self, skill_id: str, version: int) -> list[Trajectory]:
        return [t for t in self.items if t.skill_versions.get(skill_id) == version]

    def __len__(self) -> int:
        return len(self.items)


def make_buffer(cfg: dict, seed: int) -> TrajectoryBuffer:
    return TrajectoryBuffer(size=cfg.get("size", 64), policy=cfg.get("policy", "reservoir"), seed=seed)


def _stratified(items: list[Trajectory], size: int, rng: random.Random) -> list[Trajectory]:
    """Keep strata (category x outcome) as balanced as possible."""
    strata: dict[tuple, list[Trajectory]] = defaultdict(list)
    for t in items:
        strata[(t.category, t.success)].append(t)
    keys = sorted(strata, key=str)
    for k in keys:
        rng.shuffle(strata[k])
    out: list[Trajectory] = []
    while len(out) < size and any(strata[k] for k in keys):
        for k in keys:
            if strata[k] and len(out) < size:
                out.append(strata[k].pop())
    return out


def _signature(t: Trajectory) -> set[str]:
    seq = t.tool_sequence()
    grams = {f"{a}>{b}" for a, b in zip(seq, seq[1:])} | set(seq)
    grams.add(f"ok={t.success}")
    grams.add(f"cat={t.category}")
    return grams


def _kcenter(items: list[Trajectory], size: int) -> list[Trajectory]:
    """Greedy k-center under Jaccard distance on tool-sequence signatures."""
    sigs = [_signature(t) for t in items]

    def dist(a: set, b: set) -> float:
        u = len(a | b)
        return 1.0 - (len(a & b) / u if u else 1.0)

    chosen = [0]
    mind = [dist(sigs[0], s) for s in sigs]
    while len(chosen) < min(size, len(items)):
        i = max(range(len(items)), key=lambda j: (mind[j], -j))
        chosen.append(i)
        mind = [min(mind[j], dist(sigs[i], sigs[j])) for j in range(len(items))]
    return [items[i] for i in sorted(set(chosen))]
