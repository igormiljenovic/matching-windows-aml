"""Amount-and-time matching baseline (stage 4, docs/PREREGISTRATION_STAGE4.md).

The simplest ranking that uses the same information as the pass-through test of nna.scoring.conservation, without any
null model: for an outflow of account u, the candidates are u's most recent `max_scan` inflows within the preceding
window, exactly as in the detector, and

    match    score 1 / (1 + d*),       d* = min_i |log x - log y_i|  (floored at log(1 + min_rel), amounts in cents)
    match_m  score 1 / (1 + m * d*),   m  = number of candidates, a crude control for the chance of a close match

The best-matching inflow inherits the score of the outflow it explains (the larger one if several), so the baseline has
the same retrospective access to later payments as the detector. A transaction's score is the maximum of its outflow
and inflow scores; transactions without any candidate score 0. No chains, no calibration, no labels.
"""
from __future__ import annotations

import numpy as np
from numba import njit


@njit(cache=True)
def _match(t, src, dst, logx, n_acc, window, max_scan, min_d):
    n = len(t)
    out1 = np.zeros(n); in1 = np.zeros(n)
    out2 = np.zeros(n); in2 = np.zeros(n)
    ring = np.full((n_acc, max_scan), -1, dtype=np.int32)
    head = np.zeros(n_acc, dtype=np.int64)
    for i in range(n):
        u = src[i]; v = dst[i]
        if u == v:
            continue
        best_d = 1e18; best_j = -1; cnt = 0
        for k in range(max_scan):
            j = ring[u, k]
            if j < 0 or t[i] - t[j] > window or t[j] > t[i]:
                continue
            cnt += 1
            d = abs(logx[i] - logx[j])
            if d < best_d:
                best_d = d; best_j = j
        if best_j >= 0:
            d = max(best_d, min_d)
            s1 = 1.0 / (1.0 + d)
            s2 = 1.0 / (1.0 + cnt * d)
            out1[i] = s1; out2[i] = s2
            if s1 > in1[best_j]:
                in1[best_j] = s1
            if s2 > in2[best_j]:
                in2[best_j] = s2
        ring[v, head[v] % max_scan] = i
        head[v] += 1
    return np.maximum(out1, in1), np.maximum(out2, in2)


def match_scores(t: np.ndarray, src: np.ndarray, dst: np.ndarray, amount: np.ndarray, n_accounts: int, *,
                 window: int, max_scan: int = 64, min_rel: float = 1e-4) -> dict[str, np.ndarray]:
    """{"match": ..., "match_m": ...} per transaction of a time-sorted stream; window in minutes."""
    if np.isnan(amount).all():  # datasets without amounts: nothing to match
        z = np.zeros(len(t))
        return {"match": z, "match_m": z.copy()}
    logx = np.log(np.maximum(np.nan_to_num(amount, nan=1.0), 1e-2))
    a, b = _match(t.astype(np.int64), src.astype(np.int64), dst.astype(np.int64), logx, int(n_accounts),
                  int(window), int(max_scan), float(np.log1p(min_rel)))
    return {"match": a, "match_m": b}
