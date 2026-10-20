"""Nested null model of counterparty choice.

Generative story for a transaction sent by account u (in region A = R(u)) at time t, given
everything observed before t:

  local     with probability n_uv / (n_u + alpha) repeat an earlier counterparty v,
            with probability alpha / (n_u + alpha) choose a new one;
  global    a new counterparty's region is B ~ P(B | A), a Dirichlet-smoothed estimate of the
            past A -> B flow share with a gravity prior (B's share of all inflow);
  regional  the account within B is v ~ P(v | B), proportional to v's past in-activity + beta
            (degree-corrected configuration model within the region).

Hence P(v | u) = n_uv/(n_u+alpha) + alpha/(n_u+alpha) * P(B|A) * P(v|B) and, by the chain rule,
the surprise of choosing a new counterparty decomposes exactly into
  -log P(new | u)  +  -log P(B | A)  +  -log P(v | B)
       local             global            regional

All counts are causal (strictly earlier transactions); self-loops are ignored.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl


@dataclass(frozen=True)
class NestedParams:
    alpha: float = 1.0      # novelty concentration (fitted)
    kappa: float = 50.0     # strength of the gravity prior on region choice
    beta: float = 0.5       # pseudo in-activity of every account


def causal_counts(df: pl.DataFrame, region: np.ndarray) -> pl.DataFrame:
    """Add causal counters; df must be time-sorted and exclude self-loops."""
    reg = pl.Series("reg", region)
    d = df.with_columns(
        pl.col("src").map_batches(lambda s: pl.Series(region[s.to_numpy()]), return_dtype=pl.Int32).alias("ra"),
        pl.col("dst").map_batches(lambda s: pl.Series(region[s.to_numpy()]), return_dtype=pl.Int32).alias("rb"),
    )
    d = d.with_columns(
        pl.int_range(pl.len()).over("src", "dst").alias("n_uv"),
        pl.int_range(pl.len()).over("src").alias("n_u"),
        pl.int_range(pl.len()).over("dst").alias("in_v"),
    ).with_columns((pl.col("n_uv") == 0).alias("is_new"))
    # region-level counts of *new-counterparty* flows (the boundary conditions of a region)
    d = d.with_columns(
        (pl.col("is_new").cast(pl.Int64).cum_sum() - pl.col("is_new").cast(pl.Int64)).alias("_new_total"),
    )
    d = d.with_columns(
        (pl.col("is_new").cast(pl.Int64).cum_sum().over("ra", "rb") - pl.col("is_new").cast(pl.Int64)).alias("c_ab"),
        (pl.col("is_new").cast(pl.Int64).cum_sum().over("ra") - pl.col("is_new").cast(pl.Int64)).alias("c_a"),
        (pl.col("is_new").cast(pl.Int64).cum_sum().over("rb") - pl.col("is_new").cast(pl.Int64)).alias("c_b_in"),
        pl.int_range(pl.len()).over("rb").alias("in_b"),
    )
    del reg
    return d


def fit_alpha(d: pl.DataFrame, t_end: int, grid: np.ndarray | None = None, count: str = "n_u") -> float:
    """Maximum-likelihood novelty concentration on burn-in transactions.

    count="n_u" fits the sender-side model P(new | u); count="in_v" fits the receiving side,
    where "new" means a sender not seen before by v (identical pair event).
    """
    grid = np.geomspace(0.05, 50, 60) if grid is None else grid
    b = d.filter(pl.col("t") < t_end)
    n_u = b[count].to_numpy().astype(float); new = b["is_new"].to_numpy()
    ll = [np.sum(np.where(new, np.log(a / (n_u + a)), np.log(n_u / (n_u + a) + 1e-300))) for a in grid]
    return float(grid[int(np.argmax(ll))])


def fit_alpha_daily(d: pl.DataFrame, burn_in_end_day: int, trailing: int = 3, count: str = "n_u") -> np.ndarray:
    """Online re-estimation: alpha for day D is the ML estimate on days [D - trailing, D) (causal);
    days inside the burn-in use the burn-in estimate. Returns one value per day index."""
    day = (d["t"] // 1440).to_numpy()
    n_days = int(day.max()) + 1
    burn = fit_alpha(d, burn_in_end_day * 1440, count=count)
    out = np.full(n_days, burn)
    grid = np.geomspace(0.05, 500, 80)
    n_all = d[count].to_numpy().astype(float); new_all = d["is_new"].to_numpy()
    order = np.argsort(day, kind="stable"); bounds = np.searchsorted(day[order], np.arange(n_days + 1))
    for dd in range(burn_in_end_day, n_days):
        lo, hi = bounds[max(0, dd - trailing)], bounds[dd]
        if hi - lo < 1000:
            out[dd] = out[dd - 1]
            continue
        idx = order[lo:hi]; n = n_all[idx]; new = new_all[idx]
        ll = [np.sum(np.where(new, np.log(a / (n + a)), np.log(n / (n + a) + 1e-300))) for a in grid]
        out[dd] = float(grid[int(np.argmax(ll))])
    return out


def choice_surprise(d: pl.DataFrame, region: np.ndarray, p: NestedParams) -> pl.DataFrame:
    """Per-transaction surprise of the counterparty choice, total and per scale."""
    n_regions = int(region.max()) + 1
    size_b = np.bincount(region, minlength=n_regions).astype(float)
    a, k, be = p.alpha, p.kappa, p.beta
    d = d.with_columns(
        # gravity prior: B's share of past new-counterparty inflow (uniform before any data)
        ((pl.col("c_b_in") + 1.0) / (pl.col("_new_total") + n_regions)).alias("g_b"),
        pl.col("rb").map_batches(lambda s: pl.Series(size_b[s.to_numpy()]), return_dtype=pl.Float64).alias("size_b"),
    ).with_columns(
        ((pl.col("alpha_row") if "alpha_row" in d.columns else pl.lit(a))
         / (pl.col("n_u") + (pl.col("alpha_row") if "alpha_row" in d.columns else pl.lit(a)))).alias("p_new"),
        ((pl.col("c_ab") + k * pl.col("g_b")) / (pl.col("c_a") + k)).alias("p_b_given_a"),
        ((pl.col("in_v") + be) / (pl.col("in_b") + be * pl.col("size_b"))).alias("p_v_given_b"),
    ).with_columns(
        (pl.col("n_uv") / pl.col("n_u").cast(pl.Float64).clip(lower_bound=1e-12) * (1 - pl.col("p_new"))
         + pl.col("p_new") * pl.col("p_b_given_a") * pl.col("p_v_given_b"))
        .alias("p_choice"),
    )
    return d.with_columns(
        (-pl.col("p_choice").log()).alias("s_choice"),
        # scale attribution (meaningful for new counterparties; zero otherwise)
        pl.when(pl.col("is_new")).then(-pl.col("p_new").log()).otherwise(0.0).alias("s_local_novel"),
        pl.when(pl.col("is_new")).then(-pl.col("p_b_given_a").log()).otherwise(0.0).alias("s_global"),
        pl.when(pl.col("is_new")).then(-pl.col("p_v_given_b").log()).otherwise(0.0).alias("s_regional"),
    )
