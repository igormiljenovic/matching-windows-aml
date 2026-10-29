"""Split an IBM AMLworld Large split into independent Medium-sized time segments (v3 evaluation).

The Large splits (about 180M transactions) do not fit the in-memory pipeline (the frozen v2 run on the
13.5M-row Ethereum data already peaked at 19 GB of the 20 GB WSL limit). The rule below is fixed before
any Large label is seen: the active period (shortest initial span holding 99.5% of the transactions,
as in nna.data.registry.periods_for) is cut into consecutive blocks of SEG_DAYS = 16 days, the span of
the Medium splits; an incomplete last block is dropped. Every block becomes a stand-alone dataset with
times rebased to its first day and dense account ids, and is split 40/30/30 like any other dataset.
Laundering attempts that cross a block boundary are cut; each block starts without history.

Input:  data/processed/ibm_<split>.unsorted.parquet  (nna.data.ibm.prepare_ibm_schema_lazy, sort_output=False)
Output: data/processed/ibm_<split>_s<k>.parquet, data/processed/ibm_<split>_segments.json

Usage: bash scripts/run.sh scripts/v3/segment_large.py HI-Large
"""
from __future__ import annotations

import json
import sys

import numpy as np
import polars as pl

from nna.data.registry import DAY, PROCESSED

SEG_DAYS = 16
COVERAGE = 0.995


def main(split: str) -> None:
    src = PROCESSED / f"ibm_{split}.unsorted.parquet"
    lf = pl.scan_parquet(src)
    counts = (lf.select((pl.col("t") // DAY).alias("day")).group_by("day").len().collect(engine="streaming").sort("day"))
    per_day = np.zeros(int(counts["day"].max()) + 1, dtype=np.int64)
    per_day[counts["day"].to_numpy()] = counts["len"].to_numpy()
    active = int(np.searchsorted(np.cumsum(per_day) / per_day.sum(), COVERAGE) + 1)
    n_seg = active // SEG_DAYS
    meta = {"split": split, "active_days": active, "seg_days": SEG_DAYS, "segments": []}
    print(f"{split}: {per_day.sum():,} tx, active {active} days -> {n_seg} segments of {SEG_DAYS} days", flush=True)
    for k in range(n_seg):
        d0, d1 = k * SEG_DAYS, (k + 1) * SEG_DAYS
        seg = (lf.filter((pl.col("t") >= d0 * DAY) & (pl.col("t") < d1 * DAY)).collect(engine="streaming")
               .sort("t", maintain_order=True))
        ids = pl.concat([seg["src"], seg["dst"]]).unique().sort()
        remap = pl.DataFrame({"old": ids, "new": np.arange(len(ids), dtype=np.int32)})
        seg = (seg.join(remap.rename({"old": "src", "new": "src_new"}), on="src", how="left", maintain_order="left")
               .join(remap.rename({"old": "dst", "new": "dst_new"}), on="dst", how="left", maintain_order="left")
               .with_columns((pl.col("t") - d0 * DAY).alias("t"), pl.col("src_new").alias("src"), pl.col("dst_new").alias("dst"))
               .drop("src_new", "dst_new"))
        name = f"ibm_{split}_s{k + 1}"
        seg.write_parquet(PROCESSED / f"{name}.parquet", compression="zstd")
        info = {"name": name, "days": [d0, d1], "tx": seg.height, "accounts": len(ids),
                "positives": int(seg["label"].sum()), "rate": float(seg["label"].mean())}
        meta["segments"].append(info)
        print(info, flush=True)
        del seg, remap
    (PROCESSED / f"ibm_{split}_segments.json").write_text(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
