"""E2 report (docs/PLAN_v4.md): how v2 and v3 respond to the changed tempo of the attempts.

Lift = AUPRC / positive rate, on the test period. D = lift(f = 1) / lift(f), read by the rule fixed in the plan:
D >= 3 tempo is a strong cause of the drop, 1.5 <= D < 3 a partial cause, D < 1.5 not the main cause.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e2_report.py
Output: results/v4/e2/report.json and a table on stdout.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from nna.eval.protocol import DAY

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"


def metrics(y: np.ndarray, s: np.ndarray) -> dict:
    s = np.nan_to_num(s.astype(np.float64), nan=0.0, posinf=1e300)
    order = np.lexsort((np.arange(len(s)), -s))
    k = max(1, int(round(0.01 * len(y))))
    return {"auprc": float(average_precision_score(y, s)), "lift": float(average_precision_score(y, s) / y.mean()), "r@1%": float(y[order[:k]].sum() / y.sum()),
            "p@100": float(y[order[:100]].mean()), "p@1000": float(y[order[:1000]].mean())}


def row(name: str) -> dict | None:
    f = R / f"exp_ensemble/{name}_metis64_R20/scores_test.parquet"
    fs = R / f"v4/e2/struct/{name}_metis.parquet"
    if not (f.exists() and fs.exists()):
        return None
    e = pl.read_parquet(f, columns=["t", "src", "dst", "label", PRIMARY, f"{PRIMARY}_p"])
    s = pl.read_parquet(fs, columns=["a", "day", "p_struct"])
    e = e.with_columns((pl.col("t") // DAY).cast(pl.Int32).alias("day"), pl.int_range(pl.len()).alias("rid"))
    t = (e.join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    y = t["label"].to_numpy()
    p2 = np.clip(np.nan_to_num(t[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0), 1e-300, 1.0)
    ps = np.clip(np.minimum(1.0, 2 * np.minimum(t["p1"].fill_null(1.0).to_numpy(), t["p2"].fill_null(1.0).to_numpy())), 1e-300, 1.0)
    info = json.loads((R / f"v4/e2/{name}.json").read_text())
    return {"dataset": name, "positives": int(y.sum()), "rate": float(y.mean()), "v2": metrics(y, t[PRIMARY].to_numpy()), "v3": metrics(y, -np.log(p2) - np.log(ps)),
            "moved": info["moved"], "wrapped": info["wrapped"], "tx_per_attempt_test": info["after"]["test"]["tx_per_attempt_mean"], "span_test": info["after"]["test"]["span_days_median"]}


def main() -> None:
    names = sorted({f.stem[:-len("_metis")] for f in (R / "v4/e2/struct").glob("*_metis.parquet")})
    rows = [r for r in (row(n) for n in names) if r]
    base = {re.sub(r"-f[\dp]+$", "", r["dataset"]): r for r in rows if r["dataset"].endswith("-f1")}
    print("%-16s %6s %6s | %7s %6s %6s %5s %6s | %7s %6s %6s %5s %6s | %5s %6s %8s" % ("dataset", "pos", "rate%", "v2 AUPRC", "lift", "D", "P100", "R@1%", "v3 AUPRC", "lift", "D", "P100", "R@1%", "tx/at", "span", "wrapped"))
    for r in rows:
        b = base.get(re.sub(r"-f[\dp]+$", "", r["dataset"]))
        for m in ("v2", "v3"):
            r[m]["D"] = b[m]["lift"] / r[m]["lift"] if b else None
        fmt = lambda x: "   n/a" if x is None else "%6.2f" % x
        print("%-16s %6d %6.3f | %.5f %6.1f %s %5.2f %6.3f | %.5f %6.1f %s %5.2f %6.3f | %5.2f %6.1f %8d" % (
            r["dataset"], r["positives"], 100 * r["rate"], r["v2"]["auprc"], r["v2"]["lift"], fmt(r["v2"]["D"]), r["v2"]["p@100"], r["v2"]["r@1%"],
            r["v3"]["auprc"], r["v3"]["lift"], fmt(r["v3"]["D"]), r["v3"]["p@100"], r["v3"]["r@1%"], r["tx_per_attempt_test"], r["span_test"], r["wrapped"]))
    (R / "v4/e2/report.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
