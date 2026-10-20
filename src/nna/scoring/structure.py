"""Structure-level (multi-transaction) tests under the nested null model.

chains  pass-through hops matched by the local conservation test are linked into layering
        chains; a chain's surprise is the sum of its hops' surprises, and a chain that returns
        to its origin account is a cycle. Every transaction gets the surprise of the most
        surprising chain it belongs to (computed forward, propagated backward).

fans    fan-out: number of new counterparties of u in a sliding window vs. its expectation
        sum_i P(new | u) under the local novelty model; fan-in: the same on the receiving side,
        with P(new sender | v) = alpha_in / (in_v + alpha_in). Under the null the counts are Poisson-binomial,
        approximated by Poisson; the score is -log P(K >= k).
"""
from __future__ import annotations

import numpy as np
import polars as pl
from numba import njit
from scipy import stats


@njit(cache=True)
def _chains_forward(src, dst, s_hop, match, s_close):
    n = len(src)
    c = np.zeros(n); terms = np.zeros(n, dtype=np.int64)
    origin = src.copy(); cyc = np.zeros(n, dtype=np.bool_)
    for i in range(n):
        j = match[i]
        if j >= 0:
            c[i] = c[j] + s_hop[i]; terms[i] = terms[j] + 1; origin[i] = origin[j]
            if dst[i] == origin[i]:
                cyc[i] = True
                c[i] += s_close[i]; terms[i] += 1
        else:
            c[i] = s_hop[i]; terms[i] = 1 if s_hop[i] > 0 else 0
    return c, terms, cyc


@njit(cache=True)
def _propagate_back(match, score, flag):
    best = score.copy(); bflag = flag.copy()
    for i in range(len(match) - 1, -1, -1):
        j = match[i]
        if j >= 0:
            if best[i] > best[j]:
                best[j] = best[i]
            bflag[j] = bflag[j] or bflag[i]
    return best, bflag


def chain_scores(src: np.ndarray, dst: np.ndarray, s_hop: np.ndarray, match: np.ndarray,
                 s_close: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(chain surprise, number of terms, on-a-cycle flag) per transaction; stream time-sorted.

    Under the null the hop tests are independent with -log p ~ Exp(1), so a chain with L terms
    and summed surprise c has p = P(Gamma(L, 1) >= c) (Fisher's method). Using this p instead of
    the raw sum keeps long chains of weak coincidental matches from accumulating evidence.
    """
    c, terms, cyc = _chains_forward(src.astype(np.int64), dst.astype(np.int64), s_hop.astype(np.float64),
                                    match.astype(np.int64), s_close.astype(np.float64))
    chain = np.where(terms > 0, -stats.gamma.logsf(c, np.maximum(terms, 1)), 0.0)
    chain = np.minimum(np.nan_to_num(chain, nan=0.0, posinf=700.0), 700.0)  # p floor ~1e-304
    best, on_cycle = _propagate_back(match.astype(np.int64), chain, cyc)
    return best, terms, on_cycle


def _poisson_surprise(k: np.ndarray, m: np.ndarray) -> np.ndarray:
    k = np.asarray(k, dtype=float); m = np.maximum(np.asarray(m, dtype=float), 1e-12)
    s = np.where(k > 0, -stats.poisson.logsf(k - 1, m), 0.0)
    return np.minimum(np.nan_to_num(s, nan=0.0, posinf=700.0), 700.0)


def fan_scores(d: pl.DataFrame, window: int, alpha_in: float | pl.Expr) -> pl.DataFrame:
    """Add s_fan_out and s_fan_in; d needs t, src, dst, is_new, p_new, in_v."""
    w = f"{int(window)}i"
    newi = pl.col("is_new").cast(pl.Float64)
    d = d.with_columns(
        newi.rolling_sum_by("t", window_size=w).over("src").alias("k_out"),
        pl.col("p_new").rolling_sum_by("t", window_size=w).over("src").alias("m_out"),
        newi.rolling_sum_by("t", window_size=w).over("dst").alias("k_in"),
        (pl.lit(alpha_in) / (pl.col("in_v") + pl.lit(alpha_in)) if not isinstance(alpha_in, pl.Expr)
         else alpha_in / (pl.col("in_v") + alpha_in)).rolling_sum_by("t", window_size=w).over("dst").alias("m_in"),
    )
    s_out = _poisson_surprise(d["k_out"].to_numpy(), d["m_out"].to_numpy())
    s_in = _poisson_surprise(d["k_in"].to_numpy(), d["m_in"].to_numpy())
    return d.with_columns(pl.Series("s_fan_out", s_out), pl.Series("s_fan_in", s_in))


def forward_max(d: pl.DataFrame, col: str, key: str, window: int) -> pl.Series:
    """For each row, max of `col` over rows with the same `key` in [t, t + window].

    Gives every member of a fan the score the fan reaches within the window (detection
    delay <= window), mirroring how chain scores are propagated backwards.
    """
    tmax = int(d["t"].max())
    rev = d.select(pl.col(key), (tmax - pl.col("t")).alias("tr"), pl.col(col)).reverse()
    m = rev.select(pl.col(col).rolling_max_by("tr", window_size=f"{int(window)}i").over(key))[col]
    return m.reverse().alias(f"{col}_fwd")
