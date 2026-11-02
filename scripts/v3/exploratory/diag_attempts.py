"""EXPLORATORY, after the v3 freeze; changes no method and no frozen result.
On the test periods the Large segments show a median of 1 labelled transaction per attempt and a span of 0 h (Medium: 3 and 29 h).
Are the attempts really stretched over time in the Large splits, or does the preparation or the segmentation break them up?
A: the raw Patterns file, independent of our join. B: the processed table, whole split. C: what one segment and its test period keep.
Usage (from the repository root): bash scripts/run.sh scripts/v3/exploratory/diag_attempts.py [SPLIT ...]
Output: results/v3/exploratory/diag_attempts.json and text on stdout."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import polars as pl

from nna.data import ibm
from nna.data.registry import DAY, PROCESSED

RAW = Path("data/raw/ibm")
SEG_DAYS = 16
OUT = Path("results/v3/exploratory")


def spread(a: pl.DataFrame) -> dict:
    """a: one row per attempt with columns n (transactions) and span_days."""
    return {"attempts": a.height, "tx": int(a["n"].sum()), "n_mean": float(a["n"].mean()), "n_median": float(a["n"].median()),
            "n_p90": float(a["n"].quantile(0.9)), "span_days_median": float(a["span_days"].median()),
            "span_days_p90": float(a["span_days"].quantile(0.9)), "span_over_5d": float((a["span_days"] > 5).mean()),
            "span_over_16d": float((a["span_days"] > 16).mean())}


def from_patterns(split: str) -> dict:
    p = RAW / f"{split}_Patterns.txt"
    begins = sum(line.startswith("BEGIN") for line in open(p, encoding="utf-8"))
    d = ibm.parse_patterns(p).with_columns(pl.col("timestamp").str.strptime(pl.Datetime, "%Y/%m/%d %H:%M").alias("ts"))
    a = d.group_by("attempt", "pattern").agg(pl.len().alias("n"), ((pl.col("ts").max() - pl.col("ts").min()).dt.total_minutes() / DAY).alias("span_days"))
    out = {"begin_lines": begins, "all": spread(a), "first_day": str(d["ts"].min()), "last_day": str(d["ts"].max())}
    out["typology"] = {t: spread(a.filter(pl.col("pattern") == t)) for t in sorted(a["pattern"].unique())}
    return out


def from_processed(split: str) -> dict:
    f = PROCESSED / f"ibm_{split}.unsorted.parquet"
    if not f.exists():
        f = PROCESSED / f"ibm_{split}.parquet"
    d = pl.scan_parquet(f).filter(pl.col("label") == 1).select("t", "attempt").collect(engine="streaming")
    in_att = d.filter(pl.col("attempt") >= 0)
    a = in_att.group_by("attempt").agg(pl.len().alias("n"), ((pl.col("t").max() - pl.col("t").min()) / DAY).alias("span_days"))
    out = {"positives": d.height, "pos_in_attempt": float((d["attempt"] >= 0).mean()), "all": spread(a)}

    # what a block of SEG_DAYS days and its test period (days 11..15 of the block) keep of each attempt
    x = in_att.with_columns((pl.col("t") // DAY).alias("day")).with_columns((pl.col("day") // SEG_DAYS).alias("seg"), (pl.col("day") % SEG_DAYS).alias("d"))
    size = a.select("attempt", pl.col("n").alias("n_total"))
    seg = (x.group_by("attempt", "seg").agg(pl.len().alias("n_seg"), (pl.col("d") >= 11).sum().alias("n_test"))
           .join(size, on="attempt"))
    per = seg.group_by("attempt").agg(pl.len().alias("segments"))
    test = seg.filter(pl.col("n_test") > 0)
    out["blocks"] = {"segments_per_attempt_mean": float(per["segments"].mean()), "attempts_in_one_block": float((per["segments"] == 1).mean()),
                     "share_of_attempt_in_block": float((seg["n_seg"] / seg["n_total"]).mean()), "tx_per_attempt_in_block": float(seg["n_seg"].mean()),
                     "tx_per_attempt_in_test": float(test["n_test"].mean()), "share_of_attempt_in_test": float((test["n_test"] / test["n_total"]).mean())}
    return out


def main() -> None:
    res = {}
    for split in sys.argv[1:] or ["HI-Medium", "LI-Medium", "HI-Large", "LI-Large"]:
        res[split] = {"patterns": from_patterns(split), "processed": from_processed(split)}
        r = res[split]
        print("==", split, "patterns", r["patterns"]["first_day"], "..", r["patterns"]["last_day"], "BEGIN lines", r["patterns"]["begin_lines"])
        print("  raw patterns:", json.dumps(r["patterns"]["all"]))
        print("  processed   :", r["processed"]["positives"], "positives,", round(r["processed"]["pos_in_attempt"], 4), "in attempts;", json.dumps(r["processed"]["all"]))
        print("  blocks      :", json.dumps(r["processed"]["blocks"]))
        for t, v in r["patterns"]["typology"].items():
            print("   %-15s attempts %6d  n mean %6.2f median %5.1f  span days median %6.2f p90 %6.2f  >16d %.3f" % (t, v["attempts"], v["n_mean"], v["n_median"], v["span_days_median"], v["span_days_p90"], v["span_over_16d"]))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "diag_attempts.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
