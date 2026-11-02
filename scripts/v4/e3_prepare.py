"""E3 (docs/PLAN_v4.md): a whole IBM Large split as one time-sorted dataset, without the 16-day blocks of v3.

Input:  data/processed/ibm_<split>.unsorted.parquet (scripts/v3/prepare_large.sh)
Output: data/processed/ibm_<split>_full.parquet, registered as dataset <split>-full

Usage (from the repository root): bash scripts/run.sh scripts/v4/e3_prepare.py HI-Large
"""
from __future__ import annotations

import sys

import polars as pl

from nna.data.registry import PROCESSED


def main(split: str) -> None:
    out = PROCESSED / f"ibm_{split}_full.parquet"
    if out.exists():
        print(f"skip {split}")
        return
    d = pl.read_parquet(PROCESSED / f"ibm_{split}.unsorted.parquet").sort("t", maintain_order=True)
    tmp = out.with_suffix(".tmp")  # another lane waits for this file, so it must appear complete
    d.write_parquet(tmp, compression="zstd")
    tmp.rename(out)
    print(split, d.shape, "accounts", int(max(d["src"].max(), d["dst"].max()) + 1), "days", int(d["t"].max() // 1440))


if __name__ == "__main__":
    main(sys.argv[1])
