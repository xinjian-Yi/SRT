"""Operational coverage.

A held-out old task t is covered when one of the skills the frozen retriever selects for t
has an active predicate whose input belongs to t's behavior cluster. The rule uses no
post-update reward.   Cov = |covered| / |old tasks|
"""
from __future__ import annotations

from typing import Callable

from ..core.types import Task


def covered_tasks(tasks: list[Task], suites, skills_for: Callable[[Task], list[str]]) -> set[str]:
    out: set[str] = set()
    for t in tasks:
        for sid in skills_for(t):
            if any(p.cluster_id == t.cluster for p in suites.active(sid)):
                out.add(t.task_id)
                break
    return out


def coverage(tasks: list[Task], suites, skills_for: Callable[[Task], list[str]]) -> float:
    return len(covered_tasks(tasks, suites, skills_for)) / len(tasks) if tasks else 0.0


def erosion_split(rows: list[dict]) -> dict:
    """rows: {covered: bool, lost_reward: bool} per (accepted update, old task)."""
    out = {}
    for name, flag in (("covered", True), ("uncovered", False)):
        sub = [r for r in rows if bool(r["covered"]) == flag]
        out[name] = sum(r["lost_reward"] for r in sub) / len(sub) if sub else 0.0
        out[f"n_{name}"] = len(sub)
    out["ratio"] = out["uncovered"] / out["covered"] if out["covered"] else float("inf")
    return out
