"""E6, part 2c (docs/PLAN_v4.md): when are the labelled addresses active at all? Counts only, no detector.

At most 10% of the labelled addresses have a row in the proposed 100-day window. If their activity is somewhere else, the rule
of E6 says that the window changes or the dataset goes. Every STEP-th day from AWS Public Blockchain is downloaded, counted and
deleted, so nothing stays on the disk.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e6_eth_scan.py LABEL_CSV START END STEP
Output: results/v4/e6/eth_scan.json (a partial file is kept while it runs, and a restart continues from it)
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import polars as pl

BASE = "https://aws-public-blockchain.s3.us-east-2.amazonaws.com"
OUT = Path("results/v4/e6")


def one_day(day: date, known: list[str], tmp: Path) -> tuple[dict, set[str]]:
    xml = urllib.request.urlopen(f"{BASE}/?list-type=2&prefix=v1.0/eth/transactions/date={day}/", timeout=120).read().decode()
    keys = re.findall(r"<Key>([^<]+)</Key>", xml)
    row = {"day": str(day), "files": len(keys), "rows": 0, "touching": 0, "into_labelled": 0, "out_of_labelled": 0}
    seen: set[str] = set()
    for k in keys:
        urllib.request.urlretrieve(f"{BASE}/{k}", tmp)
        d = (pl.scan_parquet(tmp).select("from_address", "to_address", "value", "receipt_status")
             .filter((pl.col("value") > 0) & (pl.col("receipt_status") == 1) & pl.col("to_address").is_not_null())
             .select(pl.col("from_address").str.to_lowercase().alias("a"), pl.col("to_address").str.to_lowercase().alias("b"))
             .filter(pl.col("a") != pl.col("b"))
             .with_columns(pl.col("a").is_in(known).alias("al"), pl.col("b").is_in(known).alias("bl")).collect())
        row["rows"] += d.height
        row["touching"] += d.filter(pl.col("al") | pl.col("bl")).height
        row["into_labelled"] += int(d["bl"].sum())
        row["out_of_labelled"] += int(d["al"].sum())
        seen |= set(d.filter(pl.col("al"))["a"].to_list()) | set(d.filter(pl.col("bl"))["b"].to_list())
        tmp.unlink()
    row["addresses"] = len(seen)
    return row, seen


def main(label_csv: str, start: str, end: str, step: int) -> None:
    known = pl.read_csv(label_csv, columns=["address"], infer_schema_length=0).with_columns(pl.col("address").str.strip_chars().str.to_lowercase()).unique()["address"].to_list()
    OUT.mkdir(parents=True, exist_ok=True)
    partial, tmp = OUT / "eth_scan.partial.json", OUT / "eth_scan.tmp.parquet"
    state = json.loads(partial.read_text()) if partial.exists() else {"labelled": len(known), "step": step, "rows": [], "failed": [], "first_seen": {}}
    done = {r["day"] for r in state["rows"]}
    day, stop = date.fromisoformat(start), date.fromisoformat(end)
    while day < stop:
        if str(day) not in done:
            for attempt in range(3):
                try:
                    row, seen = one_day(day, known, tmp)
                    state["rows"].append(row)
                    for a in seen:
                        state["first_seen"].setdefault(a, str(day))
                    break
                except Exception as e:  # a failed day is recorded and does not stop the scan
                    if attempt == 2:
                        state["failed"].append({"day": str(day), "error": repr(e)[:200]})
                    time.sleep(10)
            partial.write_text(json.dumps(state))
            print(day, state["rows"][-1] if state["rows"] else None, flush=True)
        day += timedelta(days=step)
    state["rows"].sort(key=lambda r: r["day"])
    first = sorted(state.pop("first_seen").values())
    state["addresses_seen_on_sampled_days"] = len(first)
    state["first_seen_by_year"] = {y: sum(f.startswith(y) for f in first) for y in sorted({f[:4] for f in first})}
    state["first_seen_before_hack"] = sum(f < "2019-01-13" for f in first)
    (OUT / "eth_scan.json").write_text(json.dumps(state, indent=1))
    partial.unlink()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]))
