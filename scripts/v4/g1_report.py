"""Gate G1 (docs/PLAN_v4.md, section 7) from the results of the laptop and the server, and the summary of E10.

Regression of E0 on datasets rerun on the server: their processed tables are the same files, so the rows are identical by
construction; the check here compares the AUPRC reported by each run, with the rule of scripts/v4/check_regression.py.

Usage (from the repository root): bash scripts/run.sh scripts/v4/g1_report.py
Input: results/v4/e5/*.json, results/v4/e10/*.json and the same folders under results/v4/server/
Output: results/v4/g1.json and tables on stdout.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import polars as pl

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
_spec = importlib.util.spec_from_file_location("e5_prototype", Path(__file__).with_name("e5_prototype.py"))
e5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e5)
_spec = importlib.util.spec_from_file_location("e10_fusion", Path(__file__).with_name("e10_fusion.py"))
e10 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e10)


def merged_e5() -> dict:
    rows = {}
    for f in [*sorted((R / "v4/server/e5").glob("v3_tpm_rho0.01_H5_hub50*.json")), *sorted((R / "v4/e5").glob("v3_tpm_rho0.01_H5_hub50*.json"))]:
        rows.update(json.loads(f.read_text())["rows"])
    return rows


def merged_e10() -> dict:
    rows = {}
    for f in [*sorted((R / "v4/server/e10").glob("fusion*.json")), *sorted((R / "v4/e10").glob("fusion*.json"))]:
        rows.update(json.loads(f.read_text())["rows"])
    return rows


def regression_by_metrics() -> list[dict]:
    out = []
    for d in ("HI-Medium", "LI-Medium"):
        row = {"dataset": d}
        for per in ("test", "val"):
            a = R / f"exp_ensemble/{d}_metis64_R20/metrics_{per}.csv"
            b = R / f"exp_ensemble/{d}_metis64_R20_e0/metrics_{per}.csv"
            if a.exists() and b.exists():
                x, y = [float(pl.read_csv(f).filter(pl.col("score") == PRIMARY)["auprc"][0]) for f in (a, b)]
                row[per] = {"frozen": x, "rerun": y, "rel": abs(y - x) / x}
        row["pass"] = all(row.get(p, {"rel": 9})["rel"] <= 0.02 for p in ("test", "val"))
        out.append(row)
    return out


def main() -> None:
    rows = merged_e5()
    gate = e5.gate(rows)
    fusion = merged_e10()
    summary = {}
    for m in e10.METHODS:
        fam, by = [], {}
        for f, ds in e10.FAMILIES.items():
            ds = [d for d in ds if d in fusion and m in fusion[d]["methods"]]
            if ds:
                by[f] = float(np.mean([fusion[d]["methods"][m]["auprc"] / max(x["auprc"] for x in fusion[d]["methods"].values()) for d in ds]))
                fam.append(by[f])
        summary[m] = {"mean_relative_auprc": float(np.mean(fam)) if fam else None, "by_family": by}
    res = {"regression_medium": regression_by_metrics(), "e5_rows": rows, "gate": gate, "e10_rows": fusion, "e10_summary": summary}
    (R / "v4").mkdir(parents=True, exist_ok=True)
    (R / "v4/g1.json").write_text(json.dumps(res, indent=1))

    print("Regression of E0 on Medium (AUPRC, rule: at most 2%)")
    for r in res["regression_medium"]:
        print(" ", r["dataset"], {p: {k: round(v, 5) for k, v in r[p].items()} for p in ("test", "val") if p in r}, "pass" if r["pass"] else "FAIL")
    print("\nCases against the lists (validation)")
    print("%-12s %8s %8s %8s %8s | %8s %7s" % ("dataset", "v2", "v3", "B2", "cases", "largest", "ratio"))
    for n, r in rows.items():
        print("%-12s %8.4f %8.4f %8.4f %8.4f | %7.2f%% %7.2f" % (n, r["v2"]["auprc"], r["v3"]["auprc"], r["b2"]["auprc"], r["v4"]["auprc"], 100 * r["structure"]["largest_share"], r["concentration"]["ratio"]))
    print("\nReview: attempts found with the rows of the first 100 cases, cases / v2 / v3; labelled rows in no attempt: share, touch attempt accounts")
    for n, r in rows.items():
        if "review" in r:
            print("  %-12s %4d / %4d / %4d   none %5.1f%% touch %5.1f%%" % (n, r["review"]["attempts_v4"], r["review"]["attempts_v2"], r["review"]["attempts_v3"], 100 * r["none"]["share_of_positives"], 100 * r["none"]["touch_attempt_account"]))
    print("\nG1:", json.dumps(gate, indent=1))
    print("\nE10, AUPRC on validation")
    names = list(fusion)
    print("%-15s" % "method" + "".join("%10s" % n[:9] for n in names))
    for m in e10.METHODS:
        print("%-15s" % m + "".join(("%10.4f" % fusion[n]["methods"][m]["auprc"]) if m in fusion[n]["methods"] else "%10s" % "-" for n in names))
    print("\nE10, R@1% on validation")
    for m in ("v2", "v3", "tier_1000", "rrf_v2_v3", "rrf_core", "rrf_fans"):
        print("%-15s" % m + "".join(("%10.3f" % fusion[n]["methods"][m]["r@1%"]) if m in fusion[n]["methods"] else "%10s" % "-" for n in names))
    print("\nE10, P@100 on validation")
    for m in ("v2", "v3", "tier_1000", "rrf_v2_v3", "rrf_core", "rrf_fans"):
        print("%-15s" % m + "".join(("%10.2f" % fusion[n]["methods"][m]["p@100"]) if m in fusion[n]["methods"] else "%10s" % "-" for n in names))
    print("\nE10, mean relative AUPRC over families (rule of the plan)")
    for m, v in sorted(summary.items(), key=lambda kv: -(kv[1]["mean_relative_auprc"] or 0)):
        print("%-15s %.3f  %s" % (m, v["mean_relative_auprc"] or 0, {k: round(x, 2) for k, x in v["by_family"].items()}))


if __name__ == "__main__":
    main()
