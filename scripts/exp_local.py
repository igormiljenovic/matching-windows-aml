"""Go/no-go experiment: local flow-conservation test vs. MIDAS baselines on IBM AMLworld."""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import polars as pl

from nna.baselines.midas import midas
from nna.data import ibm
from nna.eval.protocol import DAY, Periods, evaluate, typology_recall
from nna.scoring.conservation import pass_through_scores

ROOT = Path(__file__).resolve().parents[1]


def null_logamount_params(df: pl.DataFrame, p: Periods) -> tuple[np.ndarray, np.ndarray]:
    """Per payment format Normal(mu, sigma) of log-amount, fitted on burn-in non-self-loop data."""
    burn = df.filter((pl.col("t") < p.burn_in_end * DAY) & (pl.col("src") != pl.col("dst")))
    stats = burn.group_by("fmt").agg(
        pl.col("amount_usd").clip(lower_bound=1e-2).log().mean().alias("mu"),
        pl.col("amount_usd").clip(lower_bound=1e-2).log().std().alias("sigma"))
    g = df.join(stats, on="fmt", how="left").select(
        pl.col("mu").fill_null(stats["mu"].mean()), pl.col("sigma").fill_null(stats["sigma"].mean()))
    return g["mu"].to_numpy(), g["sigma"].to_numpy()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="HI-Small")
    ap.add_argument("--window-hours", type=float, default=48)
    args = ap.parse_args()

    df = ibm.load(args.split, ROOT / "data/processed")
    t = df["t"].to_numpy(); src = df["src"].to_numpy(); dst = df["dst"].to_numpy()
    amt = df["amount_usd"].to_numpy()
    n_acc = int(max(src.max(), dst.max()) + 1)
    p = Periods()

    timings = {}
    t0 = time.perf_counter()
    s_midas = midas(src, dst, t // 60, relational=False)
    timings["midas"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    s_midas_r = midas(src, dst, t // 60, relational=True)
    timings["midas_r"] = time.perf_counter() - t0

    mu, sigma = null_logamount_params(df, p)
    t0 = time.perf_counter()
    s_out, s_in, _ = pass_through_scores(t, src, dst, amt, mu, sigma, n_acc,
                                      window=int(args.window_hours * 60))
    timings["conservation"] = time.perf_counter() - t0

    scored = df.with_columns(
        pl.Series("midas", s_midas), pl.Series("midas_r", s_midas_r),
        pl.Series("cons_out", s_out), pl.Series("cons_in", s_in),
        pl.Series("cons", np.maximum(s_out, s_in)),
        pl.Series("amount_only", np.abs(np.log(np.maximum(amt, 1e-2)) - mu) / sigma),
    )
    cols = ["midas", "midas_r", "amount_only", "cons_out", "cons_in", "cons"]
    out_dir = ROOT / "results" / "exp_local" / args.split
    out_dir.mkdir(parents=True, exist_ok=True)
    scored.select("t", "src", "dst", "label", "pattern", "attempt", *cols).write_parquet(out_dir / "scores.parquet")

    pl.Config.set_tbl_rows(100); pl.Config.set_tbl_cols(20); pl.Config.set_tbl_width_chars(200)
    print("runtime (s):", {k: round(v, 1) for k, v in timings.items()}, "| transactions", len(t))
    for period in ("val", "test", "tail"):
        res = evaluate(scored, cols, period)
        print(f"\n[{args.split}] period={period}")
        print(res.with_columns(pl.col(pl.Float64).round(4)))
        res.write_csv(out_dir / f"metrics_{period}.csv")
    typ = typology_recall(scored, ["midas_r", "cons"], "test", frac=0.01)
    print("\nper-typology at 1% alert budget (test):")
    print(typ.with_columns(pl.col(pl.Float64).round(3)))
    typ.write_csv(out_dir / "typology_test.csv")


if __name__ == "__main__":
    main()
