"""E2 (docs/PLAN_v4.md): change only the tempo of the laundering attempts and keep all other traffic.

The Large splits have the same rate of new attempts per day as the Medium splits and the same number of
transactions per attempt, but the attempts last about six times longer, so more of them overlap and each one
contributes fewer rows to a given period. To reproduce that:
    t_new = t0 + f (t - t0),  t0 = first transaction of the attempt,
and a row pushed past the end E of the test period wraps around to t_new mod E, as if it belonged to an attempt that
started before the data begin. The number of positives and their density per day therefore stay the same; dropping
those rows instead would change the prevalence. Rows in no attempt, normal rows and the generator tail (t >= E) keep
their times. f = 1 reproduces the input exactly.

Usage (from the repository root): bash scripts/run.sh scripts/v4/exp_stretch.py HI-Small 6
Output: data/processed/stretch_<dataset>_f<f>.parquet (registered as dataset <dataset>-f<f>), results/v4/e2/<dataset>-f<f>.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import polars as pl

from nna.data import registry
from nna.data.registry import DAY, PROCESSED

OUT = Path("results/v4/e2")


def stretch(df: pl.DataFrame, f: float, end_minute: int) -> tuple[pl.DataFrame, dict]:
    """df: time-sorted table; returns the table with new times, time-sorted, and how many rows moved."""
    move = (pl.col("attempt") >= 0) & (pl.col("label") == 1) & (pl.col("t") < end_minute)
    t0 = pl.col("t").filter(pl.col("label") == 1).min().over("attempt")
    d = df.with_columns(pl.when(move).then(t0 + ((pl.col("t") - t0) * f).round().cast(pl.Int64)).otherwise(pl.col("t")).alias("_t"))
    info = {"f": f, "rows": d.height, "moved": int(d.select(move.sum()).item()),
            "wrapped": int(d.select(((pl.col("_t") >= end_minute) & move).sum()).item())}
    d = d.with_columns(pl.when(move).then(pl.col("_t") % end_minute).otherwise(pl.col("t")).alias("t")).drop("_t")
    return d.sort("t", maintain_order=True), info


def attempt_stats(df: pl.DataFrame, a: int, b: int) -> dict:
    """What a period [a, b) in days shows of the attempts: rows per attempt and the span of those rows."""
    x = df.filter((pl.col("attempt") >= 0) & (pl.col("label") == 1) & (pl.col("t") >= a * DAY) & (pl.col("t") < b * DAY))
    g = x.group_by("attempt").agg(pl.len().alias("n"), ((pl.col("t").max() - pl.col("t").min()) / DAY).alias("span"))
    return {"positives_in_attempts": x.height, "attempts": g.height, "tx_per_attempt_mean": float(g["n"].mean()),
            "tx_per_attempt_median": float(g["n"].median()), "span_days_median": float(g["span"].median())}


def main(name: str, f: float) -> None:
    df, _ = registry.load(name)
    p = registry.periods_for(df.filter(pl.col("src") != pl.col("dst")))
    new, info = stretch(df, f, p.test_end * DAY)
    p2 = registry.periods_for(new.filter(pl.col("src") != pl.col("dst")))
    if p2 != p:
        raise ValueError(f"the periods changed: {p} -> {p2}")
    tag = f"f{f:g}".replace(".", "p")
    new.write_parquet(PROCESSED / f"stretch_{name}_{tag}.parquet", compression="zstd")
    info |= {"dataset": f"{name}-{tag}", "periods": [p.burn_in_end, p.val_end, p.test_end],
             "before": {"val": attempt_stats(df, p.burn_in_end, p.val_end), "test": attempt_stats(df, p.val_end, p.test_end)},
             "after": {"val": attempt_stats(new, p.burn_in_end, p.val_end), "test": attempt_stats(new, p.val_end, p.test_end)}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}-{tag}.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info))


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))
