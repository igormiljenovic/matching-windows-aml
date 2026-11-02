"""E6 (docs/PLAN_v4.md): is ETH-Cryptopia usable? When are the labelled addresses active in the proposed window?

Only counts per day of the transactions that touch a labelled address, and how many labelled addresses are active in each
period. No detector is involved, so this tells nothing about how any method performs. The decision whether the dataset stays
in the plan is made from these counts, before the freeze.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e6_eth_activity.py LABEL_CSV FILE [FILE ...]
Output: results/v4/e6/eth_activity.json and a table on stdout.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import polars as pl

BURN_VAL_END = "2019-01-13"   # the hack; the test period starts here


def main(label_csv: str, files: list[str]) -> None:
    lab = pl.read_csv(label_csv, columns=["address"], infer_schema_length=0).with_columns(pl.col("address").str.strip_chars().str.to_lowercase()).unique()
    d = (pl.scan_parquet(files).select("block_timestamp", "from_address", "to_address", "value", "receipt_status")
         .filter((pl.col("value") > 0) & (pl.col("receipt_status") == 1) & pl.col("to_address").is_not_null())
         .with_columns(pl.col("block_timestamp").dt.date().alias("day"), pl.col("from_address").str.to_lowercase().alias("a"), pl.col("to_address").str.to_lowercase().alias("b")))
    per_day = d.group_by("day").agg(pl.len().alias("rows")).collect(engine="streaming")
    a = d.join(lab.lazy().rename({"address": "a"}), on="a", how="inner").select("day", pl.col("a").alias("addr"), "value").collect(engine="streaming")
    b = d.join(lab.lazy().rename({"address": "b"}), on="b", how="inner").select("day", pl.col("b").alias("addr"), "value").collect(engine="streaming")
    touch = pl.concat([a, b])
    daily = touch.group_by("day").agg(pl.len().alias("touching"), pl.col("addr").n_unique().alias("addresses")).join(per_day, on="day", how="right").with_columns(pl.col("touching").fill_null(0), pl.col("addresses").fill_null(0)).sort("day")
    cut = pl.lit(BURN_VAL_END).str.to_date()
    before, after = touch.filter(pl.col("day") < cut), touch.filter(pl.col("day") >= cut)
    res = {"labelled": lab.height, "days": daily.height, "rows": int(daily["rows"].sum()), "touching_rows": touch.height, "rows_before_hack": before.height, "rows_from_hack": after.height,
           "addresses_active_before": before["addr"].n_unique(), "addresses_active_from_hack": after["addr"].n_unique(),
           "daily": [{"day": str(r["day"]), "rows": r["rows"], "touching": r["touching"], "addresses": r["addresses"]} for r in daily.to_dicts()]}
    out = Path("results/v4/e6")
    out.mkdir(parents=True, exist_ok=True)
    (out / "eth_activity.json").write_text(json.dumps(res, indent=1))
    print({k: v for k, v in res.items() if k != "daily"})
    print(daily.tail(40))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
