"""Calibration and combination of per-scale scores into FDR-controlled alerts.

1. Conformal p-values (Bates et al., Ann. Statist. 2023): each component score s is calibrated
   against the scores of an unlabeled calibration period,
       p(s) = (1 + #{cal >= s}) / (n_cal + 1).
   The calibration traffic is mostly normal (~0.1% laundering), which only makes p conservative.
2. Components are combined with Fisher's statistic T = sum_k -log p_k, which rewards the
   co-occurrence of evidence from several mechanisms (novel counterparty, pass-through, chain,
   fan). The components are dependent, so chi-square tables do not apply; instead
3. T itself is calibrated conformally (against the calibration period or a null ensemble), which
   makes the final p-values valid whatever the dependence between components, and
   Benjamini-Hochberg on them controls the false discovery rate of the alert set.
   The Cauchy combination (ACAT; Liu & Xie, JASA 2020) is kept for comparison.
4. Omnibus (default): mechanisms are grouped into families (money flow: pass-through, chains;
   novelty: fans, counterparty choice). The statistic is -log min(p_family_1, ..., p_all), where
   each p is the conformal p-value of a Fisher statistic. This union-intersection test detects
   both co-occurring evidence (IBM-style layering) and evidence confined to one family (e.g. flow
   through intermediaries camouflaged as ordinary counterparties); it is calibrated conformally
   once more, so the final p-values are valid.
"""
from __future__ import annotations

import numpy as np


def conformal_p(cal: np.ndarray, x: np.ndarray, tail: bool = True, tail_frac: float = 0.01) -> np.ndarray:
    """Conformal p-value with mid-p handling of ties and an exponential tail beyond the calibration range.

    Ties: scores are often exactly tied (e.g. a block of zeros when a test does not apply); counting
    ties as half keeps such rows near p = 0.5 instead of p = 1.
    Tail: rows scoring above every calibration score would all share p = 1/(n+1), which destroys the
    ranking among the most extreme rows (and makes min-p statistics saturate). Following the
    peaks-over-threshold approach, the p-value is continued as p_u * exp(-(x - u) / s) above the
    threshold u (the 1 - tail_frac calibration quantile), with the exponential scale s fitted by
    maximum likelihood (mean excess) to the calibration exceedances; below the calibration maximum
    the empirical conformal value is kept.
    """
    cal = np.sort(np.asarray(cal, dtype=np.float64)); x = np.asarray(x, dtype=np.float64)
    n = len(cal)
    n_gt = n - np.searchsorted(cal, x, side="right")
    n_eq = np.searchsorted(cal, x, side="right") - np.searchsorted(cal, x, side="left")
    p = (1.0 + n_gt + 0.5 * n_eq) / (n + 1.0)
    if tail and n >= 100:
        u = cal[int(np.floor((1 - tail_frac) * (n - 1)))]
        exc = cal[cal > u] - u
        if len(exc) >= 10 and exc.mean() > 0:
            s = exc.mean()
            p_u = (1.0 + np.sum(cal > u)) / (n + 1.0)
            above = x > cal[-1]
            p[above] = np.minimum(p[above], p_u * np.exp(-(x[above] - u) / s))
    return np.maximum(p, 1e-300)


def acat(pvals: np.ndarray, weights: np.ndarray | None = None) -> np.ndarray:
    """Cauchy combination statistic per row of an (n, K) p-value matrix (larger = more anomalous)."""
    # truncation at 0.99: p-values near 1 carry no evidence but would contribute -> -inf
    p = np.clip(pvals, 1e-300, 0.99)
    w = np.full(p.shape[1], 1.0 / p.shape[1]) if weights is None else np.asarray(weights) / np.sum(weights)
    # tan((0.5 - p) pi) = 1 / tan(p pi); use the asymptote for tiny p to avoid overflow
    t = np.where(p < 1e-15, 1.0 / (p * np.pi), np.tan((0.5 - p) * np.pi))
    return t @ w


def fisher(pvals: np.ndarray) -> np.ndarray:
    """Fisher combination statistic per row (larger = more anomalous)."""
    return -np.log(np.clip(pvals, 1e-300, 1.0)).sum(axis=1)


def bh(p: np.ndarray, q: float) -> np.ndarray:
    """Benjamini-Hochberg rejections at level q."""
    p = np.asarray(p)
    m = len(p)
    order = np.argsort(p)
    thr = q * np.arange(1, m + 1) / m
    ok = p[order] <= thr
    k = np.max(np.nonzero(ok)[0]) + 1 if ok.any() else 0
    rej = np.zeros(m, dtype=bool)
    rej[order[:k]] = True
    return rej


def omnibus(p_cal: np.ndarray, p_eval: np.ndarray, families: list[list[int]]) -> tuple[np.ndarray, np.ndarray]:
    """Omnibus statistic (larger = more anomalous) for calibration and evaluation rows."""
    groups = [g for g in families if g] + [list(range(p_cal.shape[1]))]
    pc, pe = [], []
    for g in groups:
        tc, te = fisher(p_cal[:, g]), fisher(p_eval[:, g])
        pc.append(conformal_p(tc, tc)); pe.append(conformal_p(tc, te))
    return -np.log(np.min(pc, axis=0)), -np.log(np.min(pe, axis=0))


def combine(scores_cal: np.ndarray, scores_eval: np.ndarray, method: str = "omnibus",
            families: list[list[int]] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Return (combined anomaly score, conformal p-value) for eval rows.

    scores_*: (n, K) matrices of component scores (larger = more anomalous).
    families: column indices per mechanism family (omnibus only; default: no families).
    """
    k = scores_cal.shape[1]
    p_cal = np.column_stack([conformal_p(scores_cal[:, j], scores_cal[:, j]) for j in range(k)])
    p_eval = np.column_stack([conformal_p(scores_cal[:, j], scores_eval[:, j]) for j in range(k)])
    if method == "omnibus":
        t_cal, t_eval = omnibus(p_cal, p_eval, families or [])
    else:
        stat = fisher if method == "fisher" else acat
        t_cal, t_eval = stat(p_cal), stat(p_eval)
    return t_eval, conformal_p(t_cal, t_eval)


def rolling_combine(X: np.ndarray, day: np.ndarray, eval_days: list[int], cal_days: int = 3,
                    method: str = "omnibus", families: list[list[int]] | None = None
                    ) -> tuple[np.ndarray, np.ndarray]:
    """Streaming variant of `combine`: rows of day D are calibrated on days [D - cal_days, D).

    Keeps calibration valid under slow drift of the normal traffic. Rows outside eval_days get NaN.
    """
    score = np.full(len(X), np.nan); pval = np.full(len(X), np.nan)
    for dd in eval_days:
        cal = X[(day >= dd - cal_days) & (day < dd)]
        ev = day == dd
        score[ev], pval[ev] = combine(cal, X[ev], method, families)
    return score, pval
