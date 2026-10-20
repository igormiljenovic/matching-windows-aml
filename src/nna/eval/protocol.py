"""Evaluation protocol for unsupervised transaction-level anomaly scores.

Time is split into fixed periods (in days since the first transaction):
  burn-in    [0, 4)   detectors may learn null-model parameters; never scored
  validation [4, 7)   hyper-parameter selection
  test       [7, 10)  reported numbers
  tail       [10, .)  generator artefact (few transactions, ~60% laundering); reported separately

Labels are never used by detectors, only here.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score, roc_auc_score

DAY = 1440  # minutes


@dataclass(frozen=True)
class Periods:
    burn_in_end: int = 4
    val_end: int = 7
    test_end: int = 10


def period_of(t_minutes: pl.Expr, p: Periods = Periods()) -> pl.Expr:
    day = t_minutes // DAY
    return (
        pl.when(day < p.burn_in_end).then(pl.lit("burn_in"))
        .when(day < p.val_end).then(pl.lit("val"))
        .when(day < p.test_end).then(pl.lit("test"))
        .otherwise(pl.lit("tail"))
    )


def precision_at_k(y: np.ndarray, s: np.ndarray, k: int) -> float:
    k = min(k, len(s))
    top = np.argpartition(-s, k - 1)[:k]
    return float(y[top].mean())


def recall_at_budget(y: np.ndarray, s: np.ndarray, frac: float) -> float:
    k = max(1, int(round(frac * len(s))))
    top = np.argpartition(-s, k - 1)[:k]
    return float(y[top].sum() / max(1, y.sum()))


def transaction_metrics(y: np.ndarray, s: np.ndarray) -> dict[str, float]:
    """Metrics for one score vector. Ties are broken randomly but reproducibly."""
    rng = np.random.default_rng(0)
    s = s.astype(np.float64) + rng.uniform(0, 1e-9, len(s))
    return {
        "n": int(len(y)),
        "pos": int(y.sum()),
        "auprc": float(average_precision_score(y, s)),
        "auroc": float(roc_auc_score(y, s)),
        "p@100": precision_at_k(y, s, 100),
        "p@1000": precision_at_k(y, s, 1000),
        "r@0.1%": recall_at_budget(y, s, 0.001),
        "r@1%": recall_at_budget(y, s, 0.01),
    }


def evaluate(df: pl.DataFrame, score_cols: list[str], period: str = "test",
             exclude_self_loops: bool = True) -> pl.DataFrame:
    """Transaction-level metrics per score column on one period."""
    d = df.with_columns(period_of(pl.col("t")).alias("period")).filter(pl.col("period") == period)
    if exclude_self_loops:
        d = d.filter(pl.col("src") != pl.col("dst"))
    y = d["label"].to_numpy().astype(np.int8)
    rows = []
    for c in score_cols:
        m = transaction_metrics(y, d[c].fill_null(0).to_numpy())
        rows.append({"score": c, **m})
    return pl.DataFrame(rows)


def typology_recall(df: pl.DataFrame, score_cols: list[str], period: str = "test",
                    frac: float = 0.01) -> pl.DataFrame:
    """Per-typology transaction recall and attempt detection rate at an alert budget.

    An attempt counts as detected if at least one of its transactions is in the budget.
    """
    d = (df.with_columns(period_of(pl.col("t")).alias("period"))
         .filter((pl.col("period") == period) & (pl.col("src") != pl.col("dst"))))
    k = max(1, int(round(frac * d.height)))
    out = []
    for c in score_cols:
        thr = d[c].fill_null(0).top_k(k).min()
        flagged = d.with_columns((pl.col(c).fill_null(0) >= thr).alias("flag"))
        g = (flagged.filter(pl.col("attempt") >= 0)
             .group_by("pattern", "attempt").agg(pl.col("flag").any().alias("hit"), pl.col("flag").mean().alias("frac"))
             .group_by("pattern").agg(pl.col("hit").mean().alias("attempt_det"), pl.col("frac").mean().alias("txn_recall"),
                                      pl.len().alias("attempts"))
             .with_columns(pl.lit(c).alias("score")))
        out.append(g)
    return pl.concat(out).sort("score", "pattern")
