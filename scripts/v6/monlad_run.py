"""Scores of MonLAD-W (nna.baselines.monlad) at 48 h and 288 h for one or more datasets. No labels are read.
The thresholds delta = epsilon are the median transaction amount of the stream (the authors' default of 10,000 is in the
currency units of their bank data; the median puts it on the scale of each stream without using labels).

Usage (from the repository root): bash scripts/run.sh scripts/v6/monlad_run.py DATASET [DATASET ...]
Output: results/v6/monlad/<dataset>.parquet with t, src, dst, monlad_w48, monlad_w288, and <dataset>.json with the
threshold, the number of balanced states and the run time per window.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

from nna.baselines.monlad import monlad_w_scores
from nna.data import registry

OUT = Path("results/v6/monlad")
WINDOWS = (48, 288)


def main(names: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in names:
        f = OUT / f"{name}.parquet"
        if f.exists():
            print(f"skip {name}", flush=True)
            continue
        df, _ = registry.load(name)
        df = df.filter(pl.col("src") != pl.col("dst")).select("t", "src", "dst", "amount_usd")
        n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
        t = df["t"].to_numpy().astype(np.int64); src = df["src"].to_numpy().astype(np.int64)
        dst = df["dst"].to_numpy().astype(np.int64); amount = df["amount_usd"].to_numpy().astype(np.float64)
        delta = float(np.nanmedian(amount))
        cols, diag = {}, {"delta": delta}
        for w in WINDOWS:
            t0 = time.perf_counter()
            s = monlad_w_scores(t, src, dst, amount, n_acc, window=w * 60, delta=delta, eps=delta)
            cols[f"monlad_w{w}"] = s["score"].astype(np.float32)
            diag[f"w{w}"] = {k: v for k, v in s.items() if k != "score"} | {"seconds": time.perf_counter() - t0}
            print(f"{name} {w} h: {diag[f'w{w}']}", flush=True)
        df.select("t", "src", "dst").with_columns(**{k: pl.Series(v) for k, v in cols.items()}).write_parquet(f)
        (OUT / f"{name}.json").write_text(json.dumps(diag, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
