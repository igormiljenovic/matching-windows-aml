"""E6, part 2b (docs/PLAN_v4.md): what are the rows that touch the labelled addresses? Counts only, no detector.

The daily counts show that 93% of the touching rows fall on 14 and 15 January 2019, and that the activity of the labelled
addresses is otherwise about the same before and after the hack. Press reports on the analysis by Elementus mention more than
76,000 drained wallets and a second theft from 17,000 accounts about two weeks later. This describes the direction, the
counterparties and the concentration of those rows, so that the decision on the dataset can be made before the freeze.
Knowledge from this script does not enter the choice of the v4 method, which is made on validation periods by a fixed rule.

Rows are counted once here (the first version counted a row twice if both of its ends are labelled). Same filter as the adapter
nna.data.adapters.eth_stream.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e6_eth_structure.py LABEL_CSV FILE [FILE ...]
Output: results/v4/e6/eth_structure.json
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

HACK = date(2019, 1, 13)
SWEEP_END = date(2019, 1, 18)  # reports say the last funds of the first theft left on 17 January
DAYS = [date(2019, 1, d) for d in (13, 14, 15, 16, 17, 27, 28, 29, 30, 31)]


def main(label_csv: str, files: list[str]) -> None:
    lab = pl.read_csv(label_csv, columns=["address"], infer_schema_length=0).with_columns(pl.col("address").str.strip_chars().str.to_lowercase()).unique()
    known = lab["address"].to_list()
    d = (pl.scan_parquet(files).select("block_timestamp", "from_address", "to_address", "value", "receipt_status")
         .filter((pl.col("value") > 0) & (pl.col("receipt_status") == 1) & pl.col("to_address").is_not_null())
         .select(pl.col("block_timestamp").dt.date().alias("day"), pl.col("from_address").str.to_lowercase().alias("a"), pl.col("to_address").str.to_lowercase().alias("b"), (pl.col("value") / 1e18).alias("eth"))
         .filter(pl.col("a") != pl.col("b"))
         .with_columns(pl.col("a").is_in(known).alias("al"), pl.col("b").is_in(known).alias("bl"))
         .with_columns(pl.when(pl.col("day") < HACK).then(pl.lit("before")).when(pl.col("day") < SWEEP_END).then(pl.lit("sweep")).otherwise(pl.lit("after")).alias("period"))
         .collect(engine="streaming"))

    periods, active = {}, {}
    for per in ("before", "sweep", "after"):
        x = d.filter(pl.col("period") == per)
        t = x.filter(pl.col("al") | pl.col("bl"))
        active[per] = set(t.filter(pl.col("al"))["a"].to_list()) | set(t.filter(pl.col("bl"))["b"].to_list())
        days = x["day"].n_unique()
        periods[per] = {"days": days, "rows": x.height, "touching": t.height, "touching_per_day": t.height / max(1, days), "touching_per_100k_rows": 1e5 * t.height / max(1, x.height),
                        "into_labelled": int(x["bl"].sum()), "out_of_labelled": int(x["al"].sum()), "both_labelled": int((x["al"] & x["bl"]).sum()), "addresses": len(active[per]),
                        "eth_into_labelled": float(x.filter(pl.col("bl"))["eth"].sum()), "eth_out_of_labelled": float(x.filter(pl.col("al"))["eth"].sum())}
    before, sweep, after = active["before"], active["sweep"], active["after"]
    in_window = before | sweep | after
    overlap = {"labelled": lab.height, "active_in_window": len(in_window), "no_row_in_window": lab.height - len(in_window), "active_from_hack": len(sweep | after),
               "before_and_from_hack": len(before & (sweep | after)), "from_hack_not_before": len((sweep | after) - before), "after_sweep_not_before": len(after - before), "only_in_sweep": len(sweep - before - after)}

    daily = []
    for day in DAYS:
        x = d.filter(pl.col("day") == day)
        if x.height == 0:
            continue
        into = x.filter(pl.col("bl"))
        top_all = (x.group_by("b").agg(pl.col("a").n_unique().alias("senders"), pl.len().alias("rows"), pl.col("eth").sum().alias("eth"), pl.col("bl").first().alias("labelled"))
                   .sort("senders", descending=True).head(3))
        daily.append({"day": str(day), "rows": x.height, "touching": x.filter(pl.col("al") | pl.col("bl")).height, "into_labelled": into.height, "out_of_labelled": int(x["al"].sum()),
                      "distinct_senders_into_labelled": into["a"].n_unique(), "labelled_receivers": into["b"].n_unique(), "eth_into_labelled": float(into["eth"].sum()),
                      "top_receivers_of_all_rows": top_all.to_dicts()})

    long = pl.concat([d.filter(pl.col("bl")).select(pl.col("b").alias("addr"), pl.col("a").alias("other"), pl.lit("in").alias("dir"), "day", "eth", "period"),
                      d.filter(pl.col("al")).select(pl.col("a").alias("addr"), pl.col("b").alias("other"), pl.lit("out").alias("dir"), "day", "eth", "period")])
    per_addr = (long.group_by("addr").agg(pl.len().alias("rows"), (pl.col("dir") == "in").sum().alias("rows_in"), (pl.col("dir") == "out").sum().alias("rows_out"), pl.col("other").n_unique().alias("counterparties"),
                                          pl.col("eth").filter(pl.col("dir") == "in").sum().alias("eth_in"), pl.col("eth").filter(pl.col("dir") == "out").sum().alias("eth_out"),
                                          pl.col("day").min().cast(pl.Utf8).alias("first"), pl.col("day").max().cast(pl.Utf8).alias("last"),
                                          (pl.col("period") == "before").sum().alias("before"), (pl.col("period") == "sweep").sum().alias("sweep"), (pl.col("period") == "after").sum().alias("after"))
                .sort("rows", descending=True))
    total = max(1, int(per_addr["rows"].sum()))
    concentration = {f"top{k}": float(per_addr["rows"].head(k).sum() / total) for k in (1, 2, 5, 10, 50)}
    test = d.filter(pl.col("day") >= HACK)
    per_test = long.filter(pl.col("day") >= HACK).group_by("addr").len()["len"].to_numpy()
    accounts = {"active_in_test": pl.concat([test["a"], test["b"]]).n_unique(), "labelled_active_in_test": len(sweep | after),
                "rows_per_labelled_account_in_test": {"median": float(np.median(per_test)), "p90": float(np.percentile(per_test, 90)), "max": int(per_test.max())} if len(per_test) else None}

    res = {"rows": d.height, "periods": periods, "overlap": overlap, "accounts": accounts, "concentration": concentration, "daily": daily, "top_labelled": per_addr.head(15).to_dicts()}
    out = Path("results/v4/e6")
    out.mkdir(parents=True, exist_ok=True)
    (out / "eth_structure.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
