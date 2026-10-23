"""End-to-end scoring pipeline shared by experiments (identical for observed and simulated streams)."""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import polars as pl

from nna.eval.protocol import DAY, Periods
from nna.models.nested import NestedParams, causal_counts, choice_surprise, fit_alpha, fit_alpha_daily
from nna.partition.regions import assign_regions
from nna.scoring.combine import rolling_combine
from nna.scoring.conservation import pass_through_scores
from nna.scoring.structure import chain_scores, fan_scores, forward_max

# Mechanism-level components combined into the final score. The scale decomposition of the
# counterparty-choice surprise (s_local_novel + s_global + s_regional = s_choice for new
# counterparties) is kept for attribution only, since its parts are strongly dependent.
COMPONENTS = ["cons", "chain", "fan_out", "fan_in", "s_choice"]
# mechanism families for the omnibus combination (chosen on development validation data)
FAMILIES = {"flow": ["cons", "chain"], "novelty": ["fan_out", "fan_in", "s_choice"]}
VARIANTS = {  # name -> (components, combination method)
    "nested": (COMPONENTS, "omnibus"),
    "nested_fisher": (COMPONENTS, "fisher"),
    "structure_only": (["cons", "chain", "fan_out", "fan_in"], "omnibus"),
    "choice_only": (["s_choice"], "omnibus"),
    **{f"nested_wo_{c}": ([x for x in COMPONENTS if x != c], "omnibus") for c in COMPONENTS},
}


def family_index(comps: list[str]) -> list[list[int]]:
    return [[comps.index(c) for c in fam if c in comps] for fam in FAMILIES.values()]


@dataclass
class Fitted:
    """Null-model parameters estimated on the burn-in period of the observed stream."""
    alpha: float
    alpha_in: float
    fmt_mu: dict[str, float]
    fmt_sigma: dict[str, float]
    params: NestedParams
    online: bool = False                       # re-estimate novelty parameters daily (streaming)
    alpha_daily: np.ndarray | None = None      # per-day alpha of the observed stream (drives the simulator)
    burn_in_end_day: int = 0


# Reference activity: median transactions per account per day in the HI-Small burn-in period,
# for which the 48-hour window was chosen.
REF_RATE = 1.25
REF_WINDOW_HOURS = 48.0


def activity_window(df: pl.DataFrame, p: Periods, ref_hours: float = REF_WINDOW_HOURS,
                    ref_rate: float = REF_RATE) -> int:
    """Window (minutes) in which a median account makes as many transactions as in `ref_hours`
    on the reference dataset, so that structure tests mean the same on fast and slow streams."""
    burn = df.filter(pl.col("t") < p.burn_in_end * DAY)
    per = pl.concat([burn.select(pl.col("src").alias("a")), burn.select(pl.col("dst").alias("a"))]).group_by("a").len()
    rate = float(per["len"].median()) / p.burn_in_end
    return int(round(ref_hours * 60 * ref_rate / rate))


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


def fit_null(df: pl.DataFrame, region: np.ndarray, p: Periods, kappa: float = 50.0, beta: float = 0.5,
             online: bool = False) -> Fitted:
    t_burn = p.burn_in_end * DAY
    d = causal_counts(df, region)
    mu, sigma = fmt_lognormal(df, t_burn)
    alpha = fit_alpha(d, t_burn)
    return Fitted(alpha=alpha, alpha_in=fit_alpha(d, t_burn, count="in_v"), fmt_mu=mu, fmt_sigma=sigma,
                  params=NestedParams(alpha=alpha, kappa=kappa, beta=beta), online=online,
                  alpha_daily=fit_alpha_daily(d, p.burn_in_end) if online else None, burn_in_end_day=p.burn_in_end)


def account_lognormal(d: pl.DataFrame, mu_f: np.ndarray, sigma_f: np.ndarray, kappa: float = 5.0
                      ) -> tuple[np.ndarray, np.ndarray]:
    """Causal per-sender log-amount Normal, shrunk towards the payment-format parameters.

    Uses the sender's earlier outflows only: mu_u = (n * mean_u + kappa * mu_fmt) / (n + kappa), and
    sigma_u^2 = (n * var_u + kappa * sigma_fmt^2) / (n + kappa).
    """
    la = d.select(pl.col("amount_usd").fill_nan(1.0).clip(lower_bound=1e-2).log().alias("la"), "src")
    st = la.with_columns(
        (pl.col("la").cum_sum().over("src") - pl.col("la")).alias("s1"),
        ((pl.col("la") ** 2).cum_sum().over("src") - pl.col("la") ** 2).alias("s2"),
        pl.int_range(pl.len()).over("src").alias("n"))
    n = st["n"].to_numpy().astype(float); s1 = st["s1"].to_numpy(); s2 = st["s2"].to_numpy()
    mean = np.where(n > 0, s1 / np.maximum(n, 1), 0.0)
    var = np.where(n > 1, np.maximum(s2 / np.maximum(n, 1) - mean ** 2, 0.0), 0.0)
    mu = (n * mean + kappa * mu_f) / (n + kappa)
    sigma = np.sqrt((n * var + kappa * sigma_f ** 2) / (n + kappa))
    return mu, np.maximum(sigma, 0.05)


def nested_scores(df: pl.DataFrame, region: np.ndarray, n_acc: int, fitted: Fitted, *, window: int,
                  timings: dict | None = None, amount_null: str = "fmt", fans: bool = True) -> pl.DataFrame:
    """All component scores for a time-sorted, self-loop-free stream under a fixed fitted null."""
    timings = {} if timings is None else timings
    t0 = time.perf_counter()
    d = causal_counts(df, region)
    if fitted.online:  # the detector re-estimates from the stream it observes (real or simulated)
        a_day = fit_alpha_daily(d, fitted.burn_in_end_day)
        ai_day = fit_alpha_daily(d, fitted.burn_in_end_day, count="in_v")
        day = (d["t"] // DAY).to_numpy()
        d = d.with_columns(pl.Series("alpha_row", a_day[day]), pl.Series("alpha_in_row", ai_day[day]))
    d = choice_surprise(d, region, fitted.params)
    timings["choice"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    fmt = d["fmt"].cast(pl.Utf8)
    mu = np.nan_to_num(fmt.replace_strict(fitted.fmt_mu, return_dtype=pl.Float64).to_numpy())
    sigma = np.nan_to_num(fmt.replace_strict(fitted.fmt_sigma, return_dtype=pl.Float64).to_numpy(), nan=1.0)
    if amount_null == "account":
        mu, sigma = account_lognormal(d, mu, sigma)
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
    if fans:
        d = fan_scores(d, window, pl.col("alpha_in_row") if fitted.online else fitted.alpha_in)
        d = d.with_columns(forward_max(d, "s_fan_out", "src", window).alias("fan_out"),
                           forward_max(d, "s_fan_in", "dst", window).alias("fan_in"))
    else:  # memory saving for the largest graph; fan components are not part of frozen-v2
        d = d.with_columns(pl.lit(0.0).alias("fan_out"), pl.lit(0.0).alias("fan_in"))
    timings["fans"] = time.perf_counter() - t0
    return d


def add_rolling_combined(d: pl.DataFrame, comps: list[str], name: str, p: Periods,
                         method: str = "omnibus") -> pl.DataFrame:
    """Streaming combination: each day is calibrated on the three preceding days of the same stream."""
    X = d.select(comps).fill_null(0).to_numpy()
    day = (d["t"] // DAY).to_numpy()
    score, pval = rolling_combine(X, day, list(range(p.burn_in_end, p.test_end)), cal_days=3,
                                  method=method, families=family_index(comps))
    return d.with_columns(pl.Series(name, score).fill_nan(None), pl.Series(f"{name}_p", pval).fill_nan(None))
