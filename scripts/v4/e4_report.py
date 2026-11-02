"""E4 report (docs/PLAN_v4.md): relative change of the test AUPRC of frozen v2 under other seeds of the partition and the
ensemble. The rule of K4 in the pre-registration is a change below 10%. Exploratory: this runs after the labels were seen.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e4_report.py
Output: results/v4/e4/report.json and a table on stdout.
"""
from __future__ import annotations

import json
from pathlib import Path

import polars as pl

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
TAGS = {"r1": "partition seed 1", "r2": "partition seed 2", "e1": "ensemble seeds +100", "e2": "ensemble seeds +200"}


def auprc(run: str, period: str) -> float | None:
    f = R / f"exp_ensemble/{run}/metrics_{period}.csv"
    if not f.exists():
        return None
    return float(pl.read_csv(f).filter(pl.col("score") == PRIMARY)["auprc"][0])


def main() -> None:
    rows = []
    for d in ("HI-Small", "LI-Small", "TransXion"):
        base = auprc(f"{d}_metis64_R20", "test")
        base_val = auprc(f"{d}_metis64_R20", "val")
        row = {"dataset": d, "frozen_test": base, "frozen_val": base_val, "runs": {}}
        for t, name in TAGS.items():
            a, v = auprc(f"{d}_metis64_R20_{t}", "test"), auprc(f"{d}_metis64_R20_{t}", "val")
            if a is not None:
                row["runs"][t] = {"name": name, "test": a, "rel_test": (a - base) / base, "val": v, "rel_val": (v - base_val) / base_val}
        changes = [abs(x["rel_test"]) for x in row["runs"].values()]
        row["max_abs_rel_test"] = max(changes) if changes else None
        rows.append(row)
    out = R / "v4" / "e4"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(rows, indent=1))
    for r in rows:
        print(r["dataset"], "frozen %.4f" % r["frozen_test"], {t: "%+.1f%%" % (100 * x["rel_test"]) for t, x in r["runs"].items()}, "max %.1f%%" % (100 * (r["max_abs_rel_test"] or 0)))


if __name__ == "__main__":
    main()
