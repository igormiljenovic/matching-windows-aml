"""Convert raw IBM AMLworld splits into compact Parquet tables and print a profile."""
from __future__ import annotations

import argparse
from pathlib import Path

import polars as pl

from nna.data import ibm

ROOT = Path(__file__).resolve().parents[1]


def profile(df: pl.DataFrame, split: str) -> None:
    n = df.height
    n_acc = pl.concat([df["src"], df["dst"]]).n_unique()
    span_days = df["t"].max() / 1440
    lab = df.filter(pl.col("label") == 1)
    print(f"\n== {split} ==")
    print(f"transactions {n:,} | accounts {n_acc:,} | span {span_days:.1f} days")
    print(f"laundering {lab.height:,} ({100 * lab.height / n:.3f}%) | "
          f"attributed to a pattern {lab.filter(pl.col('attempt') >= 0).height:,}")
    print(f"self-loops {df.filter(pl.col('src') == pl.col('dst')).height:,}")
    print("amount_usd quantiles:",
          [round(df["amount_usd"].quantile(q), 2) for q in (0.01, 0.5, 0.99, 0.9999)])
    print(lab.group_by("pattern").agg(pl.len().alias("txns"), pl.col("attempt").n_unique().alias("attempts"))
          .sort("txns", descending=True))
    daily = df.group_by((pl.col("t") // 1440).alias("day")).agg(
        pl.len().alias("n"), pl.col("label").sum().alias("laund")).sort("day")
    print(daily.head(20))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", nargs="+", default=["HI-Small", "LI-Small"])
    args = ap.parse_args()
    for split in args.splits:
        df = ibm.prepare(split, ROOT / "data/raw/ibm", ROOT / "data/processed")
        profile(df, split)


if __name__ == "__main__":
    main()
