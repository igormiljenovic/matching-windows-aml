"""End-to-end scoring pipeline shared by experiments (identical for observed and simulated streams)."""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import polars as pl

from nna.eval.protocol import DAY, Periods
from nna.models.nested import NestedParams, causal_counts, choice_surprise, fit_alpha
from nna.partition.regions import assign_regions
from nna.scoring.combine import rolling_combine
from nna.scoring.conservation import pass_through_scores
from nna.scoring.structure import chain_scores, fan_scores, forward_max

# Mechanism-level components combined into the final score. The scale decomposition of the
# counterparty-choice surprise (s_local_novel + s_global + s_regional = s_choice for new
# counterparties) is kept for attribution only, since its parts are strongly dependent.
COMPONENTS = ["cons", "chain", "fan_out", "fan_in", "s_choice"]
VARIANTS = {
    "nested": COMPONENTS,
    "structure_only": ["cons", "chain", "fan_out", "fan_in"],
    "choice_only": ["s_choice"],
    **{f"nested_wo_{c}": [x for x in COMPONENTS if x != c] for c in COMPONENTS},
}


@dataclass
class Fitted:
    """Null-model parameters estimated on the burn-in period of the observed stream."""
    alpha: float
    alpha_in: float
    fmt_mu: dict[str, float]
    fmt_sigma: dict[str, float]
    params: NestedParams


def build_regions(df: pl.DataFrame, n_acc: int, p: Periods, method: str, k: int, seed: int = 0) -> np.ndarray:
    if method == "flat":
        return np.zeros(n_acc, dtype=np.int32)
    return assign_regions(df, p.burn_in_end * DAY, n_acc, method=method, k=k, seed=seed)


def fmt_lognormal(df: pl.DataFrame, t_end: int) -> tuple[dict[str, float], dict[str, float]]:
    st = (df.filter(pl.col("t") < t_end)
          .group_by(pl.col("fmt").cast(pl.Utf8))
          .agg(pl.col("amount_usd").clip(lower_bound=1e-2).log().mean().alias("mu"),
               pl.col("amount_usd").clip(lower_bound=1e-2).log().std().alias("sigma")))
    mu = dict(zip(st["fmt"], st["mu"])); sigma = dict(zip(st["fmt"], st["sigma"]))
    for f in df["fmt"].cast(pl.Utf8).unique():  # formats unseen in burn-in fall back to the average
        mu.setdefault(f, float(np.mean(list(mu.values())))); sigma.setdefault(f, float(np.mean(list(sigma.values()))))
    return mu, sigma


def fit_null(df: pl.DataFrame, region: np.ndarray, p: Periods) -> Fitted:
    t_burn = p.burn_in_end * DAY
    d = causal_counts(df, region)
    mu, sigma = fmt_lognormal(df, t_burn)
    alpha = fit_alpha(d, t_burn)
    return Fitted(alpha=alpha, alpha_in=fit_alpha(d, t_burn, count="in_v"), fmt_mu=mu, fmt_sigma=sigma,
                  params=NestedParams(alpha=alpha))


def nested_scores(df: pl.DataFrame, region: np.ndarray, n_acc: int, fitted: Fitted, *, window: int,
                  timings: dict | None = None) -> pl.DataFrame:
    """All component scores for a time-sorted, self-loop-free stream under a fixed fitted null."""
    timings = {} if timings is None else timings
    t0 = time.perf_counter()
    d = choice_surprise(causal_counts(df, region), region, fitted.params)
    timings["choice"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    fmt = d["fmt"].cast(pl.Utf8)
    mu = np.nan_to_num(fmt.replace_strict(fitted.fmt_mu, return_dtype=pl.Float64).to_numpy())
    sigma = np.nan_to_num(fmt.replace_strict(fitted.fmt_sigma, return_dtype=pl.Float64).to_numpy(), nan=1.0)
    t = d["t"].to_numpy(); src = d["src"].to_numpy(); dst = d["dst"].to_numpy()
    amount = d["amount_usd"].to_numpy()
    if np.isnan(amount).all():  # datasets without amounts: no conservation or chain evidence
        s_out = np.zeros(len(t)); s_in = np.zeros(len(t)); match = np.full(len(t), -1, dtype=np.int64)
    else:
        s_out, s_in, match = pass_through_scores(t, src, dst, np.nan_to_num(amount, nan=1.0), mu, sigma, n_acc,
                                                 window=window)
    chain, chain_len, on_cycle = chain_scores(src, dst, s_out, match, d["s_choice"].to_numpy())
    timings["conservation+chains"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    d = d.with_columns(pl.Series("cons", np.maximum(s_out, s_in)), pl.Series("chain", chain),
                       pl.Series("chain_len", chain_len), pl.Series("on_cycle", on_cycle))
    d = fan_scores(d, window, fitted.alpha_in)
    d = d.with_columns(forward_max(d, "s_fan_out", "src", window).alias("fan_out"),
                       forward_max(d, "s_fan_in", "dst", window).alias("fan_in"))
    timings["fans"] = time.perf_counter() - t0
    return d


def add_rolling_combined(d: pl.DataFrame, comps: list[str], name: str, p: Periods) -> pl.DataFrame:
    """Streaming combination: each day is calibrated on the three preceding days of the same stream."""
    X = d.select(comps).fill_null(0).to_numpy()
    day = (d["t"] // DAY).to_numpy()
    score, pval = rolling_combine(X, day, list(range(p.burn_in_end, p.test_end)), cal_days=3)
    return d.with_columns(pl.Series(name, score).fill_nan(None), pl.Series(f"{name}_p", pval).fill_nan(None))
