'''Paired bootstrap CIs (10,000 resamples) and Bonferroni correction.'''
from __future__ import annotations

import numpy as np


def mean_std(xs) -> tuple[float, float]:
    a = np.asarray(list(xs), dtype=float)
    return (float(a.mean()), float(a.std(ddof=1)) if len(a) > 1 else 0.0)


def paired_bootstrap_ci(a, b, n_resamples: int = 10_000, alpha: float = 0.05, seed: int = 0,
                        stat=np.mean) -> dict:
    '''CI for stat(a - b) over paired episodes; also a two-sided bootstrap p-value.

    a, b are matched per-episode scores from two arms that share proposals and
    model samples, so the resampling unit is the episode.
    '''
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != b.shape:
        raise ValueError('paired samples must have the same shape')
    d = a - b
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(d), size=(n_resamples, len(d)))
    boots = stat(d[idx], axis=1)
    lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
    p = 2 * min((boots <= 0).mean(), (boots >= 0).mean())
    return {'delta': float(stat(d)), 'lo': float(lo), 'hi': float(hi),
            'p': float(min(max(p, 1.0 / n_resamples), 1.0)), 'excludes_zero': bool(lo > 0 or hi < 0)}


def bonferroni(pvals: list[float], alpha: float = 0.05) -> dict:
    m = max(len(pvals), 1)
    adj = [min(1.0, p * m) for p in pvals]
    return {'adjusted': adj, 'significant': [p < alpha for p in adj], 'threshold': alpha / m}
