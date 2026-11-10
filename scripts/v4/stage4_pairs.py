"""Pairing check of docs/PREREGISTRATION_STAGE4.md, before any label is read: streams only (the *_labels files are not opened).

Per pair (normal, slowed; same seed and ratio): row counts, the share of identical rows (time, sender, receiver, amount, format),
the 40/30/30 periods, and where the rows that differ fall.

Usage (from the repository root): bash scripts/run.sh scripts/v4/stage4_pairs.py [SEED ...]   (default 202 203 204)
Output: results/v4/stage4/pairs.json and a table on stdout.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import polars as pl

from nna.data.registry import DAY, periods_for

D = Path("data/processed")
KEY = ["t", "src", "dst", "amount_usd", "fmt"]


def check(a: str, b: str) -> dict:
    da = pl.read_parquet(D / f"fresh_tx_{a}.parquet", columns=KEY)
    db = pl.read_parquet(D / f"fresh_tx_{b}.parquet", columns=KEY)
    pa, pb = periods_for(da), periods_for(db)
    ka = da.with_columns(pl.int_range(pl.len()).over(KEY).alias("_k"))
    kb = db.with_columns(pl.int_range(pl.len()).over(KEY).alias("_k"))
    same = ka.join(kb, on=[*KEY, "_k"], how="inner").height
    oa = ka.join(kb, on=[*KEY, "_k"], how="anti")["t"] // DAY
    ob = kb.join(ka, on=[*KEY, "_k"], how="anti")["t"] // DAY
    where = lambda d, p: {"burn_in": int((d < p.burn_in_end).sum()), "validation": int(((d >= p.burn_in_end) & (d < p.val_end)).sum()),  # noqa: E731
                          "test": int(((d >= p.val_end) & (d < p.test_end)).sum()), "after": int((d >= p.test_end).sum())}
    r = {"rows": [da.height, db.height], "identical": same, "identical_share": same / max(da.height, db.height),
         "periods": [list(pa.__dict__.values()), list(pb.__dict__.values())], "differing_normal": where(oa, pa), "differing_slowed": where(ob, pb)}
    r["paired"] = bool(da.height == db.height and r["identical_share"] > 0.99 and pa == pb)
    return r


def main(seeds: list[str]) -> None:
    res = {}
    for s in seeds:
        for ratio in ("HI", "LI"):
            a, b = f"Tide-{ratio}-s{s}", f"Tide-{ratio}-slow-s{s}"
            res[f"{ratio}-s{s}"] = r = check(a, b)
            print(f"{ratio}-s{s}: rows {r['rows']}, identical {100 * r['identical_share']:.2f}%, periods {r['periods']}, paired {r['paired']}, "
                  f"differing normal {r['differing_normal']}, slowed {r['differing_slowed']}", flush=True)
    out = Path("results/v4/stage4"); out.mkdir(parents=True, exist_ok=True)
    (out / "pairs.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:] or ["202", "203", "204"])
