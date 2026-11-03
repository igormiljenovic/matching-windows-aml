"""The gate N1-N4 of the new form of v4 (docs/PLAN_v4.md, section 7), on validation periods. Merges the laptop and the server.

N1  the rule of section 5.5: mean relative AUPRC with equal weight per family, relative to the best candidate of each dataset;
    a difference up to 2% goes to the simpler candidate
N2  mean relative AUPRC of the selected method at least 1.1 times that of v2
N3  AUPRC at least that of v2 on at least 3 of 4 stretched datasets
N4  on Tide and on AMLGentex the mean ratio of AUPRC to v2 at least 0.9, per family

Usage (from the repository root): bash scripts/run.sh scripts/v4/n_gate.py
Input: results/v4/e10, results/v4/e11, and the same folders under results/v4/server/
Output: results/v4/n_gate.json and tables on stdout.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np

R = Path("results")
_spec = importlib.util.spec_from_file_location("e10_fusion", Path(__file__).with_name("e10_fusion.py"))
e10 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e10)
WINDOWS = [96, 288, 672]
# from the simplest to the most complex: one changed parameter, then two lists, then the fusions
SIMPLE = [f"v2_w{w}" for w in WINDOWS] + ["v2multi_96_288", "v2multi_96_672", "tier_100", "tier_1000", "tier_10000", "rrf_v2_v3", "rrf_v2_struct", "minrank_core", "cauchy_core", "rrf_core"] + [f"rrf_core_w{w}" for w in WINDOWS] + ["minrank_all", "cauchy_all", "rrf_fans", "rrf_all"]


def merged() -> dict:
    rows: dict = {}
    for base in (R / "v4/server", R / "v4"):
        for f in [*sorted((base / "e10").glob("fusion*.json")), *sorted((base / "e11").glob("rows_*.json"))]:
            for name, r in json.loads(f.read_text())["rows"].items():
                rows.setdefault(name, {"rate": r["rate"], "positives": r["positives"], "methods": {}})["methods"].update(r["methods"])
    return rows


def passed_windows() -> list[int]:
    v = json.loads((R / "v4/e11/report.json").read_text())["verdict"]
    return [w for w in WINDOWS if v.get(str(w), {}).get("pass")]


def allowed(m: str, ok: list[int]) -> bool:
    """A candidate with a longer window enters only if that window passed the pilot."""
    if m.startswith(("v2_w", "rrf_core_w")):
        return int(m.rsplit("w", 1)[1]) in ok
    if m.startswith("v2multi_"):
        return all(int(x) in ok for x in m.split("_")[1:])
    return True


def main() -> None:
    rows = merged()
    ok = passed_windows()
    names = ["v2", "v3"] + [m for m in SIMPLE if allowed(m, ok)]
    best = {d: max(rows[d]["methods"][m]["auprc"] for m in names if m in rows[d]["methods"]) for d in rows}
    table, missing = {}, {}
    for m in names:
        fam = {}
        for f, ds in e10.FAMILIES.items():
            have = [d for d in ds if d in rows and m in rows[d]["methods"]]
            if have:
                fam[f] = float(np.mean([rows[d]["methods"][m]["auprc"] / best[d] for d in have]))
            if len(have) < len(ds):
                missing.setdefault(m, []).extend(d for d in ds if d not in have)
        table[m] = {"mean": float(np.mean(list(fam.values()))) if fam else 0.0, "families": fam}
    complete = [m for m in names if m not in missing]
    print("windows that passed the pilot:", ok)
    print("\n%-16s %6s  %s" % ("method", "mean", "per family"))
    for m, v in sorted(table.items(), key=lambda kv: -kv[1]["mean"]):
        print("%-16s %6.3f  %s%s" % (m, v["mean"], {k: round(x, 2) for k, x in v["families"].items()}, "" if m in complete else "  (incomplete)"))
    res: dict = {"windows_passed": ok, "table": table, "missing": missing}
    pool = [m for m in complete if m not in ("v2", "v3")]
    if not pool or "v2" not in complete:
        res["gate"] = {"complete": False}
        print("\nnot all families are in yet, the gate is not read:", sorted({d for x in missing.values() for d in x}))
    else:
        top = max(table[m]["mean"] for m in pool)
        chosen = next(m for m in SIMPLE if m in pool and table[m]["mean"] >= 0.98 * top)
        slow = {d: rows[d]["methods"][chosen]["auprc"] / rows[d]["methods"]["v2"]["auprc"] for d in e10.SLOW if d in rows and chosen in rows[d]["methods"]}
        fresh = {f: float(np.mean([rows[d]["methods"][chosen]["auprc"] / rows[d]["methods"]["v2"]["auprc"] for d in e10.FAMILIES[f]])) for f in ("Tide", "AMLGentex")}
        n2 = table[chosen]["mean"] >= 1.1 * table["v2"]["mean"]
        n3 = len(slow) == len(e10.SLOW) and sum(x >= 1.0 for x in slow.values()) >= 3
        n4 = all(x >= 0.9 for x in fresh.values())
        res["gate"] = {"complete": True, "chosen": chosen, "mean_chosen": table[chosen]["mean"], "mean_v2": table["v2"]["mean"], "N2": n2, "N3": n3, "N4": n4, "slow_ratio": slow, "fresh_ratio": fresh, "pass": bool(n2 and n3 and n4)}
        print("\nGate:", json.dumps(res["gate"], indent=1))
        shown = ["v2", "v3", chosen]
        for key, title in (("auprc", "AUPRC"), ("r@1%", "R@1%"), ("p@100", "P@100")):
            print(f"\n{title} on validation, {shown}")
            for d in rows:
                print("%-26s" % d + "".join(("%10.4f" % rows[d]["methods"][m][key]) if m in rows[d]["methods"] else "%10s" % "-" for m in shown))
    (R / "v4").mkdir(parents=True, exist_ok=True)
    (R / "v4/n_gate.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
