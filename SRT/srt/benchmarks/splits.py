"""Seeded old / held-out / new / validation splits, stratified by task family.

Sizes come from `split.old|heldout|new|validation` (absolute counts) when set, otherwise
from the `*_frac` fractions. All four splits are disjoint.
"""
from __future__ import annotations

import random
from collections import defaultdict

from ..core.types import Task
from .base import Splits

ORDER = ("old", "heldout", "new", "validation")


def make_splits(tasks: list[Task], cfg: dict, seed: int) -> Splits:
    rng = random.Random(seed)
    n = len(tasks)
    want = {}
    for k in ORDER:
        if cfg.get(k) is not None:
            want[k] = int(cfg[k])
        else:
            want[k] = int(round(n * float(cfg.get(f"{k}_frac", 0.0))))
    total = sum(want.values())
    if total > n:
        scale = n / total
        want = {k: int(v * scale) for k, v in want.items()}

    by_cat: dict[str, list[Task]] = defaultdict(list)
    for t in tasks:
        by_cat[t.category].append(t)
    out = Splits()
    # allocate each family proportionally so every split sees every family
    for cat in sorted(by_cat):
        pool = by_cat[cat]
        rng.shuffle(pool)
        share = len(pool) / n
        i = 0
        for k in ORDER:
            m = int(round(want[k] * share))
            getattr(out, k).extend(pool[i:i + m])
            i += m
    for k in ORDER:
        lst = getattr(out, k)
        rng.shuffle(lst)
        del lst[want[k]:]
    return out
