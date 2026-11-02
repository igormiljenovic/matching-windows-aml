"""E5 and E8 (docs/PLAN_v4.md): prototype of the cases on validation periods, and the criteria of gate G1.

Stage 1 is frozen v3 (Fisher of the v2 p-value and the structural p-value). The cases are ranked by T without any
calibration. The labels are used here only to measure; nothing is tuned. The thresholds below are copied from section 7
of the plan, where they were written before any result.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e5_prototype.py [--rho 0.01] [--window-days 5] [--hub 50]
Output: results/v4/e5/<tag>.json and the G1 table on stdout.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from nna.eval.protocol import DAY
from nna.scoring.cases import HUB, RHO, WINDOW_DAYS, build_cases, rerank
from nna.scoring.combine import acat

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
IBM = ["HI-Small", "LI-Small", "HI-Medium", "LI-Medium"]
OTHER = ["TransXion", "SAML-D", "Tide-HI", "Tide-LI"]
SLOW = ["HI-Small-f6"]
B2_K = 1000


def locate(name: str) -> tuple[Path, Path]:
    """(validation scores, structural p-values): reruns of E0 for the seen datasets, E2 for the stretched ones."""
    if name in SLOW:
        return R / f"exp_ensemble/{name}_metis64_R20/scores_val.parquet", R / f"v4/e2/struct/{name}_metis.parquet"
    return R / f"exp_ensemble/{name}_metis64_R20_e0/scores_val.parquet", R / f"v3/struct/{name}_metis.parquet"


def load(name: str) -> pl.DataFrame:
    f_scores, f_struct = locate(name)
    e = pl.read_parquet(f_scores, columns=["t", "src", "dst", "label", "attempt", PRIMARY, f"{PRIMARY}_p"])
    s = pl.read_parquet(f_struct, columns=["a", "day", "p_struct"])
    e = e.with_columns((pl.col("t") // DAY).cast(pl.Int32).alias("day"), pl.int_range(pl.len()).alias("rid"))
    t = (e.join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    p2 = np.clip(np.nan_to_num(t[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0), 1e-300, 1.0)
    ps = np.clip(np.minimum(1.0, 2 * np.minimum(t["p1"].fill_null(1.0).to_numpy(), t["p2"].fill_null(1.0).to_numpy())), 1e-300, 1.0)
    return t.with_columns(pl.Series("s_v2", np.nan_to_num(t[PRIMARY].to_numpy().astype(np.float64), nan=0.0, posinf=1e300)),
                          pl.Series("s_v3", -np.log(p2) - np.log(ps)), pl.Series("s_cauchy", acat(np.column_stack([p2, ps])))).drop("p1", "p2", PRIMARY, f"{PRIMARY}_p")


def order_of(score: np.ndarray) -> np.ndarray:
    return np.lexsort((np.arange(len(score)), -score))


def positions(order: np.ndarray) -> np.ndarray:
    pos = np.empty(len(order), dtype=np.int64)
    pos[order] = np.arange(len(order))
    return pos


def ranking_metrics(y: np.ndarray, pos: np.ndarray) -> dict:
    """Every list is given as distinct positions, so all methods break ties the same way."""
    k = max(1, int(round(0.01 * len(y))))
    return {"auprc": float(average_precision_score(y, -pos.astype(np.float64))), "r@1%": float(y[pos < k].sum() / max(1, y.sum())),
            "p@100": float(y[pos < 100].mean()), "p@1000": float(y[pos < 1000].mean())}


def attempts_found(att: np.ndarray, y: np.ndarray, pos: np.ndarray, n_rows: int) -> int:
    return len(np.unique(att[(pos < n_rows) & (y == 1) & (att >= 0)]))


def analyse(name: str, rho: float, window_days: int, hub: int, stat: str = "tpm", first_stage: str = "v3") -> dict:
    d = load(name)
    y = d["label"].to_numpy().astype(np.int8)
    day = d["day"].to_numpy().astype(np.int64)
    src = d["src"].to_numpy().astype(np.int64)
    dst = d["dst"].to_numpy().astype(np.int64)
    att = d["attempt"].to_numpy().astype(np.int64)
    s_v2, s_v3 = d["s_v2"].to_numpy(), d["s_v3"].to_numpy()
    n_acc = int(max(src.max(), dst.max()) + 1)
    first = int(day.min())
    s_first = d[f"s_{first_stage}"].to_numpy()
    c = build_cases(day, src, dst, s_first, n_acc, first, rho=rho, hub=hub, window_days=window_days, stat=stat)
    mask, case, n_case = c["mask"], c["case"], c["n_case"]

    pos_v2, pos_v3 = positions(order_of(s_v2)), positions(order_of(s_v3))
    pos_v4 = rerank(c["t_row"], s_first)
    # B2: the plain two-tier list, top K of v2 and then v3
    top_v2 = pos_v2 < B2_K
    pos_b2 = positions(np.lexsort((np.where(top_v2, pos_v2, pos_v3), ~top_v2)))
    res = {"dataset": name, "days": [first, int(day.max())], "rows": len(y), "positives": int(y.sum()), "rate": float(y.mean()),
           "v2": ranking_metrics(y, pos_v2), "v3": ranking_metrics(y, pos_v3), "b2": ranking_metrics(y, pos_b2), "v4": ranking_metrics(y, pos_v4)}

    # structure of the cases (no labels)
    cand = int(mask.sum())
    res["structure"] = {"candidates": cand, "cases": len(n_case), "largest_share": float(n_case.max() / cand), "largest_rows": int(n_case.max()),
                        "singleton_case_share": float(np.mean(n_case == 1)), "rows_in_size_ge3": float(n_case[n_case >= 3].sum() / cand),
                        "size_p50": float(np.median(n_case)), "size_p99": float(np.percentile(n_case, 99)), "hubs_per_window": c["hubs_per_window"]}

    # concentration: precision among candidates in cases of size >= 3 against the whole candidate list
    size_row = np.zeros(len(y), dtype=np.int64)
    size_row[mask] = n_case[case[mask]]
    big = mask & (size_row >= 3)
    res["concentration"] = {"candidate_precision": float(y[mask].mean()), "size_ge3_precision": float(y[big].mean()) if big.any() else 0.0,
                            "size_lt3_precision": float(y[mask & ~big].mean()) if (mask & ~big).any() else 0.0,
                            "candidate_recall": float(y[mask].sum() / max(1, y.sum())), "size_ge3_share_of_found": float(y[big].sum() / max(1, y[mask].sum()))}
    res["concentration"]["ratio"] = res["concentration"]["size_ge3_precision"] / max(1e-12, res["concentration"]["candidate_precision"])

    # review: attempts in the first 100 cases against the same number of rows from the top of v2 and v3
    if (att[y == 1] >= 0).any():
        top_cases = np.argsort(-c["t_case"], kind="stable")[:100]
        in_top = mask & np.isin(case, top_cases)
        n_rows = int(in_top.sum())
        res["review"] = {"rows_in_first_100_cases": n_rows, "attempts_total": len(np.unique(att[(y == 1) & (att >= 0)])),
                         "attempts_v4": len(np.unique(att[in_top & (y == 1) & (att >= 0)])),
                         "attempts_v2": attempts_found(att, y, pos_v2, n_rows), "attempts_v3": attempts_found(att, y, pos_v3, n_rows),
                         "positive_rows_v4": int(y[in_top].sum()), "positive_rows_v2": int(y[pos_v2 < n_rows].sum()), "positive_rows_v3": int(y[pos_v3 < n_rows].sum())}

        # E8: labelled rows in no attempt
        none = (y == 1) & (att < 0)
        accounts_of_attempts = np.zeros(n_acc, dtype=bool)
        accounts_of_attempts[src[(y == 1) & (att >= 0)]] = True
        accounts_of_attempts[dst[(y == 1) & (att >= 0)]] = True
        touch = none & (accounts_of_attempts[src] | accounts_of_attempts[dst])
        with_attempt = np.zeros(len(n_case), dtype=bool)
        with_attempt[case[mask & (y == 1) & (att >= 0)]] = True
        in_case_with_attempt = none & mask & (case >= 0)
        in_case_with_attempt[in_case_with_attempt] = with_attempt[case[in_case_with_attempt]]
        res["none"] = {"share_of_positives": float(none.sum() / max(1, y.sum())), "touch_attempt_account": float(touch.sum() / max(1, none.sum())),
                       "are_candidates": float((none & mask).sum() / max(1, none.sum())), "in_case_with_attempt": float(in_case_with_attempt.sum() / max(1, none.sum()))}
    return res


def gate(rows: dict) -> dict:
    """Criteria a-f of G1, as written in section 7 of docs/PLAN_v4.md."""
    ibm = [rows[n] for n in IBM if n in rows]
    out = {"ibm_datasets": [r["dataset"] for r in ibm]}
    out["a_largest_le_10pct_all"] = all(r["structure"]["largest_share"] <= 0.10 for r in ibm)
    out["b_ratio_ge2_on_3of4"] = sum(r["concentration"]["ratio"] >= 2 for r in ibm) >= 3
    out["c_ge_max_v2_v3_on_3of4"] = sum(r["v4"]["auprc"] >= max(r["v2"]["auprc"], r["v3"]["auprc"]) for r in ibm) >= 3
    out["c_ge_b2_on_3of4"] = sum(r["v4"]["auprc"] >= r["b2"]["auprc"] for r in ibm) >= 3
    out["d_review_on_3of4"] = sum(("review" in r) and r["review"]["attempts_v4"] >= max(r["review"]["attempts_v2"], r["review"]["attempts_v3"]) for r in ibm) >= 3
    slow = [rows[n] for n in SLOW if n in rows]
    out["e_slow"] = bool(slow) and all(r["v4"]["auprc"] >= max(r["v2"]["auprc"], r["v3"]["auprc"]) for r in slow)
    other = [rows[n] for n in OTHER if n in rows]
    out["f_no_harm_outside_ibm"] = bool(other) and all(r["v4"]["auprc"] >= 0.9 * r["v3"]["auprc"] for r in other)
    out["complete"] = len(ibm) == len(IBM) and len(slow) == len(SLOW) and len(other) == len(OTHER)
    out["pass_all"] = out["complete"] and all(out[k] for k in ("a_largest_le_10pct_all", "b_ratio_ge2_on_3of4", "c_ge_max_v2_v3_on_3of4", "c_ge_b2_on_3of4", "d_review_on_3of4", "e_slow", "f_no_harm_outside_ibm"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rho", type=float, default=RHO)
    ap.add_argument("--window-days", type=int, default=WINDOW_DAYS)
    ap.add_argument("--hub", type=int, default=HUB)
    ap.add_argument("--stat", default="tpm", choices=["tpm", "bj"], help="tpm is the statistic of gate G1; bj only for the allowed iteration and the choice of variant")
    ap.add_argument("--first-stage", default="v3", choices=["v3", "cauchy", "v2"], help="v3 is the score of gate G1; the others only for exploration")
    ap.add_argument("--datasets", nargs="*", default=IBM + OTHER + SLOW)
    ap.add_argument("--suffix", default="", help="added to the name of the output file")
    args = ap.parse_args()
    rows = {}
    for n in args.datasets:
        if locate(n)[0].exists() and locate(n)[1].exists():
            rows[n] = analyse(n, args.rho, args.window_days, args.hub, args.stat, args.first_stage)
        else:
            print(f"-- {n}: not available yet")
    tag = f"{args.first_stage}_{args.stat}_rho{args.rho:g}_H{args.window_days}_hub{args.hub}"
    out = R / "v4" / "e5"
    out.mkdir(parents=True, exist_ok=True)
    g = gate(rows)
    (out / f"{tag}{args.suffix}.json").write_text(json.dumps({"args": vars(args), "rows": rows, "gate": g}, indent=1))

    print(f"{tag}: validation periods")
    print("%-12s %9s %6s | %7s %7s %7s %7s | %6s %6s %6s %6s | %6s %6s %6s" % ("dataset", "rows", "pos", "v2", "v3", "B2", "cases", "P100v2", "P100v3", "P100B2", "P100c", "R1v2", "R1v3", "R1c"))
    for n, r in rows.items():
        print("%-12s %9d %6d | %.5f %.5f %.5f %.5f | %6.2f %6.2f %6.2f %6.2f | %6.3f %6.3f %6.3f" % (n, r["rows"], r["positives"], r["v2"]["auprc"], r["v3"]["auprc"], r["b2"]["auprc"], r["v4"]["auprc"],
              r["v2"]["p@100"], r["v3"]["p@100"], r["b2"]["p@100"], r["v4"]["p@100"], r["v2"]["r@1%"], r["v3"]["r@1%"], r["v4"]["r@1%"]))
    print("\n%-12s %8s %8s %8s %8s %7s %6s | %8s %8s %6s %7s" % ("dataset", "cand", "cases", "largest", "singl%", "size3%", "p99", "prec", "prec>=3", "ratio", "found3%"))
    for n, r in rows.items():
        s, c = r["structure"], r["concentration"]
        print("%-12s %8d %8d %7.2f%% %7.1f%% %6.1f%% %6.0f | %8.4f %8.4f %6.2f %6.1f%%" % (n, s["candidates"], s["cases"], 100 * s["largest_share"], 100 * s["singleton_case_share"], 100 * s["rows_in_size_ge3"], s["size_p99"],
              c["candidate_precision"], c["size_ge3_precision"], c["ratio"], 100 * c["size_ge3_share_of_found"]))
    print("\n%-12s %10s %8s | %7s %7s %7s | %7s %7s %7s | %6s %7s %7s %8s" % ("dataset", "rows@100c", "attempts", "att c", "att v2", "att v3", "pos c", "pos v2", "pos v3", "none%", "touch%", "cand%", "w/attpt%"))
    for n, r in rows.items():
        if "review" in r:
            v, x = r["review"], r["none"]
            print("%-12s %10d %8d | %7d %7d %7d | %7d %7d %7d | %5.1f%% %6.1f%% %6.1f%% %7.1f%%" % (n, v["rows_in_first_100_cases"], v["attempts_total"], v["attempts_v4"], v["attempts_v2"], v["attempts_v3"],
                  v["positive_rows_v4"], v["positive_rows_v2"], v["positive_rows_v3"], 100 * x["share_of_positives"], 100 * x["touch_attempt_account"], 100 * x["are_candidates"], 100 * x["in_case_with_attempt"]))
    print("\nG1:", json.dumps(g, indent=1))


if __name__ == "__main__":
    main()
