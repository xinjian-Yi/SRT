"""Metrics. Accuracies are percentages and erosion is in percentage points."""
from __future__ import annotations

from collections import Counter
from typing import Iterable

import numpy as np


def accuracy(rewards: Iterable[float]) -> float:
    r = list(rewards)
    return 100.0 * float(np.mean(r)) if r else 0.0


def cpi(a_ret: float, a_adapt: float, lam: float = 1.0) -> float:
    return a_ret + lam * a_adapt


def overhead(arm_seconds: float, vanilla_seconds: float) -> float:
    """Percent wall-clock (or token) overhead of an arm over vanilla."""
    return 100.0 * (arm_seconds - vanilla_seconds) / vanilla_seconds if vanilla_seconds > 0 else float("nan")


def audit_scores(harmful: list[bool], rolled_back: list[bool]) -> dict:
    """Positive class = harmful edit that should be rolled back.

    false rollback    = benign edits rolled back / benign edits
    missed regression = harmful edits admitted   / harmful edits
    """
    tp = sum(h and r for h, r in zip(harmful, rolled_back))
    fp = sum((not h) and r for h, r in zip(harmful, rolled_back))
    fn = sum(h and (not r) for h, r in zip(harmful, rolled_back))
    tn = sum((not h) and (not r) for h, r in zip(harmful, rolled_back))
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {"f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0, "precision": prec, "recall": rec,
            "false_rollback": fp / (fp + tn) if fp + tn else 0.0,
            "missed_regression": fn / (fn + tp) if fn + tp else 0.0, "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def decision_shares(decisions: list[str]) -> dict:
    """Commit / repair / reject decomposition, as percentages of proposals.

    immediate_reject  rejected by the critical-fraction rule
    repair_entered    proposals that went through at least one repair
    repair_success    repaired-and-committed / repair_entered
    eventual_reject   immediate rejects + candidates that failed all K repairs
    """
    n = len(decisions)
    c = Counter(decisions)
    entered = c["repaired"] + c["reject_exhausted"]
    pct = lambda x: 100.0 * x / n if n else 0.0
    return {"n": n, "commit": pct(c["commit"] + c["admit_direct"]), "repair_entered": pct(entered),
            "immediate_reject": pct(c["reject"]),
            "repair_success": 100.0 * c["repaired"] / entered if entered else 0.0,
            "eventual_reject": pct(c["reject"] + c["reject_exhausted"])}


def aggregate_seeds(rows: list[dict], keys: list[str]) -> dict:
    out = {}
    for k in keys:
        vals = [float(r[k]) for r in rows if r.get(k) is not None]
        out[k] = {"mean": float(np.mean(vals)) if vals else float("nan"),
                  "std": float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0, "n": len(vals)}
    return out
