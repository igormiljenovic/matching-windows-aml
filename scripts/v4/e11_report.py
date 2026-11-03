"""E11 (docs/PLAN_v4.md): does a longer window help frozen v2 when the attempts are slow? Validation periods only.

The rule was written before the first run: a window passes the pilot if the validation AUPRC of the primary score is at least
1.25 times that of 48 h on both stretched datasets. Any drop on the ordinary datasets is reported, and the rule of section 5.5
decides later. The test periods are not read.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e11_report.py
Output: results/v4/e11/report.json and a table on stdout.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
SLOW = ["HI-Small-f6", "LI-Small-f6"]
PLAIN = ["HI-Small", "LI-Small"]
WINDOWS = [48, 96, 288, 672]
THRESHOLD = 1.25


def path(d: str, w: int) -> Path:
    if w == 48:
        return R / "exp_ensemble" / (f"{d}_metis64_R20" if d in SLOW else f"{d}_metis64_R20_e0") / "scores_val.parquet"
    return R / "exp_ensemble" / f"{d}_metis64_R20_w{w}" / "scores_val.parquet"


def metrics(f: Path) -> dict:
    e = pl.read_parquet(f, columns=["label", PRIMARY, f"{PRIMARY}_p"])
    y = e["label"].to_numpy().astype(np.int8)
    s = np.nan_to_num(e[PRIMARY].to_numpy().astype(np.float64), nan=0.0, posinf=1e300)
    p = np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0)
    order = np.argsort(-s, kind="stable")
    k = max(1, int(round(0.01 * len(y))))
    a = float(average_precision_score(y, s))
    return {"auprc": a, "lift": a / float(y.mean()), "r@1%": float(y[order[:k]].sum() / max(1, y.sum())), "p@100": float(y[order[:100]].mean()), "p@1000": float(y[order[:1000]].mean()),
            "share_p_le_1e3_unlabelled": float((p[y == 0] <= 1e-3).mean())}


def main() -> None:
    rows: dict[str, dict[str, dict]] = {}
    for d in SLOW + PLAIN:
        rows[d] = {}
        for w in WINDOWS:
            if path(d, w).exists():
                rows[d][str(w)] = metrics(path(d, w))
    print("%-13s %5s %8s %6s %7s %6s %7s %7s %10s" % ("dataset", "w", "AUPRC", "/48h", "lift", "R@1%", "P@100", "P@1000", "p<=.001"))
    for d, r in rows.items():
        for w, m in r.items():
            print("%-13s %5s %8.4f %6.2f %7.1f %6.3f %7.2f %7.3f %9.3f%%" % (d, w, m["auprc"], m["auprc"] / r["48"]["auprc"], m["lift"], m["r@1%"], m["p@100"], m["p@1000"], 100 * m["share_p_le_1e3_unlabelled"]))
    verdict = {}
    for w in WINDOWS[1:]:
        ratios = {d: rows[d][str(w)]["auprc"] / rows[d]["48"]["auprc"] for d in SLOW if str(w) in rows[d]}
        verdict[str(w)] = {"ratios": ratios, "complete": len(ratios) == len(SLOW), "pass": len(ratios) == len(SLOW) and all(x >= THRESHOLD for x in ratios.values())}
    print("\nPilot (at least %.2f times 48 h on both stretched datasets):" % THRESHOLD, json.dumps(verdict, indent=1))
    out = R / "v4" / "e11"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps({"rows": rows, "verdict": verdict}, indent=1))


if __name__ == "__main__":
    main()
