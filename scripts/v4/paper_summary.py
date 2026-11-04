"""Numbers of the section on new data in the paper, from results/ (not in git) to docs/replication_summary.json (in git).

paper/make_tables.py and the text of the paper read this file, so that no number of that section is copied by hand.
Inputs: results/v3/eval, results/v3/exploratory, results/v4/{e1,e2,e4,e9,e10,e11,paper}, results/v4/server/{e2,e3,e10,e11},
results/exp_ensemble (AMLGentex calibration).

Usage (from the repository root): bash scripts/run.sh scripts/v4/paper_summary.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl

R = Path("results")
PRIMARY_P = "dbl_fisher_wo_fans_p"
FAMILIES = {"HI-Medium": ["HI-Medium"], "LI-Medium": ["LI-Medium"], "HI-Large": [f"HI-Large-s{k}" for k in range(1, 7)],
            "LI-Large": [f"LI-Large-s{k}" for k in range(1, 7)], "AMLGentex": ["AMLGentex-100k-s0", "AMLGentex-100k-s1"]}
NEW = [n for f in ("HI-Large", "LI-Large", "AMLGentex") for n in FAMILIES[f]]


def read(path: Path):
    return json.loads(path.read_text())


def calibration() -> dict[str, dict[str, float]]:
    """Share of unlabelled test rows below 1e-3, 1e-4, 1e-6."""
    out = {r["dataset"]: {k: r["v2_p_share"][k] for k in ("0.001", "0.0001", "1e-06")} for r in read(R / "v3/exploratory/diag_large.json")}
    for n in FAMILIES["AMLGentex"]:
        e = pl.read_parquet(R / f"exp_ensemble/{n}_metis64_R20/scores_test.parquet", columns=["label", PRIMARY_P])
        p = np.nan_to_num(e[PRIMARY_P].to_numpy(), nan=1.0)[e["label"].to_numpy() == 0]
        out[n] = {"0.001": float(np.mean(p < 1e-3)), "0.0001": float(np.mean(p < 1e-4)), "1e-06": float(np.mean(p < 1e-6))}
    return out


def family(names: list[str], calib: dict, flat: dict) -> dict:
    E = [read(R / f"v3/eval/{n}.json") for n in names]
    mean = lambda f: float(np.mean([f(e) for e in E]))
    lift = [e["tx"]["v2"]["auprc"] / (e["positives"] / e["n"]) for e in E]
    vs_best = [e["diff"][f"v2 - {e['best_baseline']}"]["ci"] for e in E]
    count = lambda key: sum(bool(e["answers"][key]) for e in E)
    bh = lambda who, what: sum(e["bh_q0.1"][who][what] for e in E)
    out = {"datasets": len(names), "test_rows_mean": mean(lambda e: e["n"]), "rate_mean": mean(lambda e: e["positives"] / e["n"]),
           "v2_auprc": mean(lambda e: e["tx"]["v2"]["auprc"]), "v3_auprc": mean(lambda e: e["tx"]["v3"]["auprc"]),
           "best_baseline_auprc": mean(lambda e: e["tx"][e["best_baseline"]]["auprc"]), "best_baselines": sorted({e["best_baseline"] for e in E}),
           "lift_mean": float(np.mean(lift)), "lift_min": min(lift), "lift_max": max(lift),
           "r1_v2": mean(lambda e: e["tx"]["v2"]["r@1%"]), "r1_v3": mean(lambda e: e["tx"]["v3"]["r@1%"]),
           "p100_v2": mean(lambda e: e["tx"]["v2"]["p@100"]), "p100_v3": mean(lambda e: e["tx"]["v3"]["p@100"]),
           "v2_above_best": sum(c[0] > 0 for c in vs_best), "v2_below_best": sum(c[1] < 0 for c in vs_best),
           "q1_auprc": count("Q1_structure_adds"), "q1_recall": count("Q1_recall"), "q2_auprc": count("Q2_nesting_matters"),
           "q3_auprc": count("Q3_beats_best_baseline"), "q3_recall": count("Q3_recall"),
           "bh_v2_alerts": bh("v2", "alerts"), "bh_v2_true": bh("v2", "true"), "bh_v3_alerts": bh("v3", "alerts"), "bh_v3_true": bh("v3", "true")}
    if names[0] in calib:
        shares = [calib[n]["0.001"] for n in names]
        out |= {"k3_band_in": sum(5e-4 <= s <= 2e-3 for s in shares), "share_1e3_min": min(shares), "share_1e3_max": max(shares),
                "share_1e6_max": max(calib[n]["1e-06"] for n in names)}
    if all(n in flat for n in names):
        out |= {"v2_above_flat": sum(flat[n]["diff"]["ci"][0] > 0 for n in names), "v2_below_flat": sum(flat[n]["diff"]["ci"][1] < 0 for n in names),
                "v2_over_flat_mean": float(np.mean([flat[n]["v2"]["auprc"] / flat[n]["v2_flat"]["auprc"] for n in names]))}
    return out


def tempo() -> dict:
    a = read(R / "v3/exploratory/diag_attempts.json")
    e2 = {r["dataset"]: r for r in read(R / "v4/server/e2/report.json") + read(R / "v4/e2/report.json")}
    e3 = read(R / "v4/server/e3/report.json")
    whole = {r["dataset"]: r for r in e3["whole"]}
    paired = read(R / "v4/server/e3/paired.json")
    pick = lambda r: {"lift": r["v2"]["lift"], "r1": r["v2"]["r@1%"], "p1000": r["v2"]["p@1000"]}
    slowed = {}
    for d in ("HI-Medium", "LI-Medium", "HI-Small", "LI-Small"):
        before, after = e2[f"{d}-f1"], e2[f"{d}-f6"]
        slowed[d] = {"before": pick(before), "after": pick(after), "D": after["v2"]["D"], "D_v3": after["v3"]["D"], "tx_per_attempt_test": after.get("tx_per_attempt_test"),
                     "positives_change": after["positives"] / before["positives"] - 1}
    return {"span_days_median": {k: a[k]["patterns"]["all"]["span_days_median"] for k in a}, "tx_per_attempt": {k: a[k]["patterns"]["all"]["n_mean"] for k in a},
            "slowed": slowed, "whole": {d: pick(whole[d]) | {"share_1e3": whole[d]["share_p_le_1e3"]} for d in ("HI-Large-full", "LI-Large-full")},
            "sped_up": pick(whole["HI-Large-full-f0p1667"]),
            "segment_lift_s5_s6": {k: v["lift_v2_mean_s5_s6"] for k, v in e3["segments"].items()},
            "same_rows_lift": {fam: {w: paired[fam]["windows"][w]["lift"] for w in ("s5", "s6")} for fam in paired}}


def amlgentex_order() -> dict:
    rows = []
    for f in sorted((R / "v4/e1").glob("e1-10k-s*.json")):
        r = read(f)
        a, b = r[f"AMLGentex-{f.stem}"], r[f"AMLGentex-{f.stem}-shuf"]
        rows.append({"seed": f.stem, "pos_in_last_hour_generator": a["time"]["pos_in_last_hour"], "pos_in_last_hour_random": b["time"]["pos_in_last_hour"],
                     "midas_generator": a["metrics"]["midas_r"]["auprc"], "midas_random": b["metrics"]["midas_r"]["auprc"],
                     "v2_generator": a["metrics"]["dbl_fisher_wo_fans"]["auprc"], "v2_random": b["metrics"]["dbl_fisher_wo_fans"]["auprc"],
                     "v2_r1_random": b["metrics"]["dbl_fisher_wo_fans"]["r@1%"]})
    drops = [1 - x["midas_random"] / x["midas_generator"] for x in rows]
    return {"seeds": rows, "midas_drop_min": min(drops), "midas_drop_max": max(drops), "midas_drop_mean": float(np.mean(drops))}


def amlgentex_order_100k() -> dict:
    """The two seeds of the table in random order within the day, against the frozen evaluation of v3; test period, exploratory."""
    def score(folder: str, name: str) -> float:
        lines = (R / folder / "metrics_test.csv").read_text().splitlines()
        head = lines[0].split(",")
        rows = [dict(zip(head, x.split(","))) for x in lines[1:]]
        return next(float(r["auprc"]) for r in rows if r["score"] == name)
    out = {}
    for s in (0, 1):
        e = read(R / f"v3/eval/AMLGentex-100k-s{s}.json")["tx"]
        d = f"AMLGentex-100k-s{s}-shuf"
        m, v = score(f"exp_nested/{d}_metis64_w48", "midas_r"), score(f"exp_ensemble/{d}_metis64_R20_e0", "dbl_fisher_wo_fans")
        out[f"s{s}"] = {"midas_generator": e["midas_r"]["auprc"], "midas_random": m, "midas_drop": 1 - m / e["midas_r"]["auprc"], "v2_generator": e["v2"]["auprc"], "v2_random": v, "v2_change": v / e["v2"]["auprc"] - 1}
    return out


def stability() -> dict:
    seeds = {r["dataset"]: max(abs(x["rel_test"]) for x in r["runs"].values()) for r in read(R / "v4/e4/report.json")}
    return {"max_rel_auprc_change": seeds, "v2_machines_max_abs_diff": read(R / "v4/e9/result.json")["v2_laptop_vs_server_HI_Small"]["test"]["max_abs_diff"]}


def windows() -> dict:
    """E11: validation only, exploratory; every dataset that has been computed so far."""
    rows: dict = {}
    base: dict = {}
    for folder in ("v4/server", "v4"):
        for f in sorted((R / folder / "e11").glob("rows_*.json")):
            for name, r in read(f)["rows"].items():
                rows[name] = {m: v["auprc"] for m, v in r["methods"].items() if m.startswith("v2_w")}
        for f in sorted((R / folder / "e10").glob("fusion*.json")):
            for name, r in read(f)["rows"].items():
                base[name] = r["methods"]["v2"]["auprc"]
    return {k: {"v2": base[k], **v} for k, v in rows.items() if k in base}


def main() -> None:
    calib = calibration()
    flat = read(R / "v4/paper/v2_flat.json")
    new = [read(R / f"v3/eval/{n}.json") for n in NEW]
    count = lambda key: sum(bool(e["answers"][key]) for e in new)
    res = {"new_datasets": len(NEW), "q1_auprc": count("Q1_structure_adds"), "q1_recall": count("Q1_recall"), "q2_auprc": count("Q2_nesting_matters"),
           "q3_auprc": count("Q3_beats_best_baseline"), "q3_recall": count("Q3_recall"),
           "families": {f: family(names, calib, flat) for f, names in FAMILIES.items()},
           "tempo": tempo(), "amlgentex_order": amlgentex_order(), "amlgentex_order_100k": amlgentex_order_100k(), "gate": read(R / "v4/n_gate.json")["gate"], "stability": stability(), "windows_validation": windows()}
    Path("docs/replication_summary.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
