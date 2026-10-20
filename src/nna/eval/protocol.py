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
    s = np.nan_to_num(s.astype(np.float64), nan=0.0, posinf=1e300, neginf=-1e300) + rng.uniform(0, 1e-9, len(s))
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
             exclude_self_loops: bool = True, p: Periods = Periods()) -> pl.DataFrame:
    """Transaction-level metrics per score column on one period."""
    d = df.with_columns(period_of(pl.col("t"), p).alias("period")).filter(pl.col("period") == period)
    if exclude_self_loops:
        d = d.filter(pl.col("src") != pl.col("dst"))
    y = d["label"].to_numpy().astype(np.int8)
    rows = []
    for c in score_cols:
        m = transaction_metrics(y, d[c].fill_null(0).to_numpy())
        rows.append({"score": c, **m})
    return pl.DataFrame(rows)


def typology_recall(df: pl.DataFrame, score_cols: list[str], period: str = "test",
                    frac: float = 0.01, p: Periods = Periods()) -> pl.DataFrame:
    """Per-typology transaction recall and attempt detection rate at an alert budget.

    An attempt counts as detected if at least one of its transactions is in the budget.
    """
    d = (df.with_columns(period_of(pl.col("t"), p).alias("period"))
         .filter((pl.col("period") == period) & (pl.col("src") != pl.col("dst"))))
    k = max(1, int(round(frac * d.height)))
    out = []
    for c in score_cols:
        thr = d[c].fill_null(0).top_k(k).min()
        flagged = d.with_columns((pl.col(c).fill_null(0) >= thr).alias("flag"))
        # datasets without attempt ids: every laundering transaction is its own "attempt"
        flagged = flagged.with_columns(
            pl.when(pl.col("attempt") >= 0).then(pl.col("attempt"))
            .otherwise(pl.when(pl.col("label") == 1).then(-2 - pl.int_range(pl.len())).otherwise(-1)).alias("attempt"))
        g = (flagged.filter((pl.col("attempt") != -1) & pl.col("pattern").is_not_null())
             .group_by("pattern", "attempt").agg(pl.col("flag").any().alias("hit"), pl.col("flag").mean().alias("frac"))
             .group_by("pattern").agg(pl.col("hit").mean().alias("attempt_det"), pl.col("frac").mean().alias("txn_recall"),
                                      pl.len().alias("attempts"))
             .with_columns(pl.lit(c).alias("score")))
        out.append(g)
    return pl.concat(out).sort("score", "pattern")


def evaluate_accounts(df: pl.DataFrame, score_cols: list[str], acc_labels: pl.DataFrame, period: str = "test",
                      p: Periods = Periods()) -> pl.DataFrame:
    """Account-level metrics: an account's score is the max over its transactions in the period
    (as sender or receiver); accounts without a label are treated as negatives."""
    d = df.with_columns(period_of(pl.col("t"), p).alias("period")).filter(
        (pl.col("period") == period) & (pl.col("src") != pl.col("dst")))
    acc = pl.concat([d.select(pl.col("src").alias("id"), *score_cols), d.select(pl.col("dst").alias("id"), *score_cols)])
    acc = acc.group_by("id").agg(pl.col(score_cols).fill_null(0).max())
    acc = acc.join(acc_labels.select("id", pl.col("label").alias("_y")), on="id", how="left").with_columns(
        pl.col("_y").fill_null(0))
    y = acc["_y"].to_numpy().astype(np.int8)
    return pl.DataFrame([{"score": c, **transaction_metrics(y, acc[c].to_numpy())} for c in score_cols])
