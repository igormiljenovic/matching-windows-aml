"""Local flow-conservation (pass-through) test.

Laundering layers move value through intermediate accounts: an outflow closely matches the
value of a recent inflow. Under the local null model, an account's outflow amounts are drawn
independently of its recent inflows, with log-amount ~ Normal(mu, sigma) (fitted on burn-in
data, per payment format). For an outflow of value x at time t from account u, let
{y_i} be u's inflows in (t - window, t] and d* = min_i |log x - log y_i| the closest observed
log-ratio. The p-value of seeing a match at least this close by chance is

    p = P(exists i : |log X - log y_i| <= d*)  <=  sum_i P(|log X - log y_i| <= d*),

computed in closed form (union bound, capped at 1). The score is -log p (0 if no inflow).
Inflow-side scores are assigned symmetrically: an inflow inherits the score of the outflow
it best explains, so both hops of a pass-through are flagged (with detection delay <= window).
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit


@njit(cache=True)
def _ncdf(z):
    return 0.5 * math.erfc(-z / math.sqrt(2.0))


@njit(cache=True)
def _pass_through(t, src, dst, logx, mu, sigma, n_acc, window, max_scan, min_d):
    n = len(t)
    out_score = np.zeros(n)
    in_score = np.zeros(n)
    match = np.full(n, -1, dtype=np.int64)
    # per-account ring of recent inflow indices (most recent max_scan); int32 halves the memory
    ring = np.full((n_acc, max_scan), -1, dtype=np.int32)
    head = np.zeros(n_acc, dtype=np.int64)
    for i in range(n):
        u = src[i]; v = dst[i]
        if u == v:
            continue
        # outflow i from u: compare with u's recent inflows
        best_d = 1e18; best_j = -1
        cnt = 0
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
            p = 0.0
            for k in range(max_scan):
                j = ring[u, k]
                if j < 0 or t[i] - t[j] > window or t[j] > t[i]:
                    continue
                hi = (logx[j] + d - mu[i]) / sigma[i]
                lo = (logx[j] - d - mu[i]) / sigma[i]
                p += _ncdf(hi) - _ncdf(lo)
            p = min(max(p, 1e-300), 1.0)
            s = -math.log(p)
            out_score[i] = s
            match[i] = best_j
            if s > in_score[best_j]:
                in_score[best_j] = s
        # record i as inflow of v
        ring[v, head[v] % max_scan] = i
        head[v] += 1
    return out_score, in_score, match


def pass_through_scores(t: np.ndarray, src: np.ndarray, dst: np.ndarray, amount: np.ndarray,
                        mu: np.ndarray, sigma: np.ndarray, n_accounts: int, *,
                        window: int = 2 * 1440, max_scan: int = 64,
                        min_rel: float = 1e-4) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (outflow score, inflow score, matched inflow index or -1) per transaction.

    mu, sigma: per-transaction parameters of the null log-amount distribution of the outflow.
    min_rel: floor on the matched log-ratio (amounts are rounded to cents).
    """
    logx = np.log(np.maximum(amount, 1e-2))
    return _pass_through(t.astype(np.int64), src.astype(np.int64), dst.astype(np.int64), logx,
                         mu.astype(np.float64), sigma.astype(np.float64), int(n_accounts),
                         int(window), int(max_scan), float(np.log1p(min_rel)))
