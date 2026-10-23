"""Paired cluster bootstrap for ranking metrics.

Transactions of the same sender are dependent (a laundering attempt contributes many rows), so the
bootstrap resamples clusters (sender accounts) with replacement and expresses each replicate as
integer row weights. All methods are evaluated on the same replicates, which makes differences
paired: CI(AUPRC_a - AUPRC_b) excludes 0 => significant difference (criterion K1/K2).
"""
from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score


def cluster_weights(clusters: np.ndarray, n_boot: int, seed: int = 0) -> np.ndarray:
    """(n_boot, n_rows) integer weights: multiplicity of each row's cluster in each replicate."""
    _, inv = np.unique(clusters, return_inverse=True)
    n_c = inv.max() + 1
    rng = np.random.default_rng(seed)
    W = np.empty((n_boot, len(clusters)), dtype=np.float32)
    for b in range(n_boot):
        mult = np.bincount(rng.integers(0, n_c, n_c), minlength=n_c)
        W[b] = mult[inv]
    return W


def _ap_sorted(y_sorted: np.ndarray, w_sorted: np.ndarray) -> float:
    """Weighted average precision for rows already sorted by descending (distinct) score.

    Equals sklearn's average_precision_score with sample weights; zero-weight rows contribute nothing.
    """
    pos = w_sorted * y_sorted
    tp = np.cumsum(pos)
    fp = np.cumsum(w_sorted - pos)
    total = tp[-1]
    if total <= 0:
        return 0.0
    m = pos > 0
    return float(np.sum(pos[m] * tp[m] / (tp[m] + fp[m])) / total)


def paired_bootstrap(y: np.ndarray, scores: dict[str, np.ndarray], clusters: np.ndarray, *,
                     n_boot: int = 200, seed: int = 0, alpha: float = 0.05) -> dict:
    """Percentile CIs of AUPRC per method and of all pairwise differences."""
    rng = np.random.default_rng(seed)
    jitter = {k: s.astype(np.float64) + rng.uniform(0, 1e-9, len(s)) for k, s in scores.items()}
    # replicates are drawn exactly as in cluster_weights, but generated one at a time (memory)
    _, inv = np.unique(clusters, return_inverse=True)
    n_c = inv.max() + 1
    rng_w = np.random.default_rng(seed)
    yf = y.astype(np.float64)
    order = {k: np.argsort(-s, kind="stable") for k, s in jitter.items()}
    y_sorted = {k: yf[o] for k, o in order.items()}
    inv_sorted = {k: inv[o] for k, o in order.items()}
    reps = {k: np.empty(n_boot) for k in scores}
    for b in range(n_boot):
        mult = np.bincount(rng_w.integers(0, n_c, n_c), minlength=n_c).astype(np.float64)
        for k in jitter:
            reps[k][b] = _ap_sorted(y_sorted[k], mult[inv_sorted[k]])
    lo, hi = 100 * alpha / 2, 100 * (1 - alpha / 2)
    out = {"methods": {}, "diffs": {}}
    for k, s in jitter.items():
        out["methods"][k] = {"auprc": float(average_precision_score(y, s)),
                             "ci": [float(np.percentile(reps[k], lo)), float(np.percentile(reps[k], hi))]}
    names = list(scores)
    for i, a in enumerate(names):
        for b_ in names[i + 1:]:
            d = reps[a] - reps[b_]
            out["diffs"][f"{a} - {b_}"] = {"mean": float(d.mean()),
                                            "ci": [float(np.percentile(d, lo)), float(np.percentile(d, hi))],
                                            "significant": bool(np.percentile(d, lo) > 0 or np.percentile(d, hi) < 0)}
    return out
