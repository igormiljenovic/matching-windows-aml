"""E0 check (docs/PLAN_v4.md): do the reruns reproduce the frozen v2 outputs?

Rules fixed before any rerun was looked at. The simulator changed on 2026-10-22 18:45 (commit 564f397: same
distribution, different random draws), so:
  Tide-HI, Tide-LI (frozen runs after the change): the primary score must be exactly identical.
  all others (frozen runs before the change): the rows must be identical and the relative AUPRC difference
  must stay at or below 2% on the test and on the validation period.
Anything else stops the work until the cause is found.

Usage (from the repository root): bash scripts/run.sh scripts/v4/check_regression.py [DATASET ...]
Output: results/v4/e0/regression.json and a table on stdout.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
from scipy.stats import spearmanr

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
EXACT = {"Tide-HI", "Tide-LI"}
TOL = 0.02
DEFAULT = ["Tide-HI", "TransXion", "HI-Small", "LI-Small", "Tide-LI", "SAML-D", "HI-Medium", "LI-Medium"]


def clean(s: pl.Series) -> np.ndarray:
    return np.nan_to_num(s.fill_null(0).to_numpy().astype(np.float64), nan=0.0, posinf=1e300)


def auprc(run_dir: str, period: str) -> float:
    """AUPRC as the run itself reported it, so both sides use the same function and the same tie-breaking."""
    m = pl.read_csv(R / f"exp_ensemble/{run_dir}/metrics_{period}.csv")
    return float(m.filter(pl.col("score") == PRIMARY)["auprc"][0])


def check(name: str) -> dict:
    a = pl.read_parquet(R / f"exp_ensemble/{name}_metis64_R20/scores_test.parquet", columns=["t", "src", "dst", "label", PRIMARY, f"{PRIMARY}_p"])
    b = pl.read_parquet(R / f"exp_ensemble/{name}_metis64_R20_e0/scores_test.parquet", columns=["t", "src", "dst", "label", PRIMARY, f"{PRIMARY}_p"])
    same_rows = a.height == b.height and all(a[c].equals(b[c]) for c in ("t", "src", "dst", "label"))
    out = {"dataset": name, "rows": a.height, "same_rows": same_rows}
    if not same_rows:
        out["pass"] = False
        return out
    sa, sb = clean(a[PRIMARY]), clean(b[PRIMARY])
    y = a["label"].to_numpy()
    frozen, rerun = f"{name}_metis64_R20", f"{name}_metis64_R20_e0"
    ap_a, ap_b = auprc(frozen, "test"), auprc(rerun, "test")
    ap_val_a, ap_val_b = auprc(frozen, "val"), auprc(rerun, "val")
    k = max(1, int(round(0.01 * len(y))))
    top_a, top_b = np.argpartition(-sa, k - 1)[:k], np.argpartition(-sb, k - 1)[:k]
    out |= {"identical_share": float(np.mean(sa == sb)), "max_abs_diff": float(np.max(np.abs(sa - sb))),
            "spearman": float(spearmanr(sa, sb).statistic), "top1pct_overlap": len(np.intersect1d(top_a, top_b)) / k,
            "auprc_test_frozen": ap_a, "auprc_test_rerun": ap_b, "rel_diff_test": abs(ap_b - ap_a) / ap_a,
            "auprc_val_frozen": ap_val_a, "auprc_val_rerun": ap_val_b, "rel_diff_val": abs(ap_val_b - ap_val_a) / ap_val_a}
    if name in EXACT:
        out["rule"] = "exact"
        out["pass"] = bool(out["identical_share"] == 1.0)
    else:
        out["rule"] = f"auprc within {TOL:.0%}"
        out["pass"] = bool(out["rel_diff_test"] <= TOL and out["rel_diff_val"] <= TOL)
    return out


def main() -> None:
    names = sys.argv[1:] or DEFAULT
    done = [n for n in names if (R / f"exp_ensemble/{n}_metis64_R20_e0/scores_val.parquet").exists()]
    rows = [check(n) for n in done]
    out = R / "v4" / "e0"
    out.mkdir(parents=True, exist_ok=True)
    (out / "regression.json").write_text(json.dumps(rows, indent=1))
    print("%-10s %-16s %-5s %9s %8s %8s | %8s %8s %7s | %8s %8s %7s" % ("dataset", "rule", "pass", "identical", "spearman", "top1%", "test_fro", "test_new", "rel", "val_fro", "val_new", "rel"))
    for r in rows:
        if not r["same_rows"]:
            print("%-10s ROWS DIFFER" % r["dataset"])
            continue
        print("%-10s %-16s %-5s %9.4f %8.5f %8.4f | %8.4f %8.4f %6.2f%% | %8.4f %8.4f %6.2f%%" % (
            r["dataset"], r["rule"], r["pass"], r["identical_share"], r["spearman"], r["top1pct_overlap"], r["auprc_test_frozen"], r["auprc_test_rerun"],
            100 * r["rel_diff_test"], r["auprc_val_frozen"], r["auprc_val_rerun"], 100 * r["rel_diff_val"]))
    print(f"{len(rows)} of {len(names)} datasets checked")


if __name__ == "__main__":
    main()
