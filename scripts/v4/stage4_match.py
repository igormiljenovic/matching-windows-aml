"""Scores of the amount-and-time matching baseline (nna.baselines.matching) at 48 h and 288 h for one or more datasets.
No labels are read. Same stream preparation as scripts/exp_ensemble.py (registry stream, self-loops removed).

Usage (from the repository root): bash scripts/run.sh scripts/v4/stage4_match.py DATASET [DATASET ...]
Output: results/v4/stage4/match/<dataset>.parquet with t, src, dst and match_w48, match_m_w48, match_w288, match_m_w288.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

from nna.baselines.matching import match_scores
from nna.data import registry

OUT = Path("results/v4/stage4/match")
WINDOWS = (48, 288)


def main(names: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in names:
        f = OUT / f"{name}.parquet"
        if f.exists():
            print(f"skip {name}", flush=True)
            continue
        t0 = time.perf_counter()
        df, _ = registry.load(name)
        df = df.filter(pl.col("src") != pl.col("dst")).select("t", "src", "dst", "amount_usd")
        n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
        t = df["t"].to_numpy(); src = df["src"].to_numpy(); dst = df["dst"].to_numpy()
        amount = df["amount_usd"].to_numpy().astype(np.float64)
        cols = {}
        for w in WINDOWS:
            s = match_scores(t, src, dst, amount, n_acc, window=w * 60)
            cols[f"match_w{w}"] = s["match"].astype(np.float32)
            cols[f"match_m_w{w}"] = s["match_m"].astype(np.float32)
        df.select("t", "src", "dst").with_columns(**{k: pl.Series(v) for k, v in cols.items()}).write_parquet(f)
        print(f"{name}: {df.height} rows, {time.perf_counter() - t0:.0f} s, matched share at 48 h "
              f"{float((cols['match_w48'] > 0).mean()):.3f}, at 288 h {float((cols['match_w288'] > 0).mean()):.3f}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
