"""Stage 5 feasibility check (docs/STAGE5_FEASIBILITY.md): does a multi-window scan rank as well as the best fixed window?

Seen data only: validation periods of the frozen detector at 48, 96, 288 and 672 h. No fresh label is read.

Usage (from the repository root):
  bash scripts/run.sh scripts/v5/feasibility.py --extract SRC   read the score files under SRC (the exp_ensemble folder) and
                                                                 write a slim extract per dataset to results/v5/feasibility/extract
  bash scripts/run.sh scripts/v5/feasibility.py                 compute the check from the extracts
Output: results/v5/feasibility/report.json and a table on stdout.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

OUT = Path("results/v5/feasibility")
EXTRACT = OUT / "extract"
PRIMARY = "dbl_fisher_wo_fans"
WINDOWS = [48, 96, 288, 672]
PLAIN = ["Tide-HI", "Tide-LI", "HI-Small", "LI-Small", "SAML-D", "TransXion"]
SLOW = ["HI-Small-f6", "LI-Small-f6"]
THRESHOLD = 0.80


def run_dir(d: str, w: int) -> str:
    if w == 48:
        return f"{d}_metis64_R20" if d in SLOW else f"{d}_metis64_R20_e0"
    return f"{d}_metis64_R20_w{w}"


def extract(src: Path) -> None:
    EXTRACT.mkdir(parents=True, exist_ok=True)
    key = ["t", "src", "dst"]
    for d in PLAIN + SLOW:
        base = None
        cols = {}
        for w in WINDOWS:
            e = pl.read_parquet(src / run_dir(d, w) / "scores_val.parquet", columns=[*key, "label", "attempt", PRIMARY, f"{PRIMARY}_p"])
            if base is None:
                base = e.select(*key, "label", "attempt")
            elif e.height != base.height or not (e.select(key) == base.select(key)).to_numpy().all() or not (e["label"] == base["label"]).all():
                raise ValueError(f"{d} w{w}: rows do not align with 48 h")
            cols[f"s{w}"] = np.nan_to_num(e[PRIMARY].to_numpy().astype(np.float64), nan=0.0, posinf=1e300)
            cols[f"p{w}"] = np.clip(np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0), 1e-300, 1.0)
        out = base.select("t", "label", "attempt").with_columns(**{k: pl.Series(v) for k, v in cols.items()})
        out.write_parquet(EXTRACT / f"{d}.parquet", compression="zstd")
        print(d, out.height, "rows", int(out["label"].sum()), "positives", flush=True)


def ap(y: np.ndarray, s: np.ndarray) -> float:
    """AP after ties are broken by row order, as in the paper (e10.metrics)."""
    order = np.lexsort((np.arange(len(s)), -s))
    pos = np.empty(len(s), dtype=np.int64)
    pos[order] = np.arange(len(s))
    return float(average_precision_score(y, -pos.astype(np.float64)))


def check() -> None:
    res: dict = {"windows": WINDOWS, "threshold": THRESHOLD, "datasets": {}}
    for d in PLAIN + SLOW:
        e = pl.read_parquet(EXTRACT / f"{d}.parquet")
        y = e["label"].to_numpy().astype(np.int8)
        s = {w: e[f"s{w}"].to_numpy() for w in WINDOWS}
        p = np.column_stack([e[f"p{w}"].to_numpy() for w in WINDOWS])
        r = {"rate": float(y.mean()), "positives": int(y.sum()), "ap": {}}
        for w in WINDOWS:
            r["ap"][f"fixed{w}"] = ap(y, s[w])
            r["ap"][f"fixed{w}_by_p"] = ap(y, -np.log(p[:, WINDOWS.index(w)]))
        pmin = p.min(axis=1)
        r["ap"]["mw_min"] = ap(y, -np.log(pmin))
        r["ap"]["mw_cauchy"] = ap(y, np.mean(np.tan((0.5 - p) * np.pi), axis=1))
        r["ap"]["mw_fisher"] = ap(y, np.sum(-2.0 * np.log(p), axis=1))
        oracle_w = max(WINDOWS, key=lambda w: r["ap"][f"fixed{w}"])
        r["oracle_window"] = oracle_w
        oracle = r["ap"][f"fixed{oracle_w}"]
        r["ratio_to_oracle"] = {m: r["ap"][m] / oracle for m in ("mw_min", "mw_cauchy", "mw_fisher", "fixed48", "fixed288")}
        r["ratio_to_48"] = {m: r["ap"][m] / r["ap"]["fixed48"] for m in ("mw_min", "mw_cauchy", "mw_fisher")}
        r["ratio_to_288"] = {m: r["ap"][m] / r["ap"]["fixed288"] for m in ("mw_min", "mw_cauchy", "mw_fisher")}
        bonf = np.minimum(1.0, len(WINDOWS) * pmin)
        r["unlabelled_share_bonferroni_p_le_1e-3"] = float((bonf[y == 0] <= 1e-3).mean())
        r["unlabelled_share_p48_le_1e-3"] = float((p[y == 0, 0] <= 1e-3).mean())
        res["datasets"][d] = r
    passes = {m: all(r["ratio_to_oracle"][m] >= THRESHOLD for r in res["datasets"].values()) for m in ("mw_min", "mw_cauchy", "mw_fisher")}
    decision = ("GO mw_min" if passes["mw_min"] else "GO mw_cauchy" if passes["mw_cauchy"] else "GO mw_fisher" if passes["mw_fisher"] else "NO-GO")
    res["passes"], res["decision"] = passes, decision
    print("%-12s %6s %8s | %-28s | %-24s | %s" % ("dataset", "oracle", "AP", "AP 48 / 96 / 288 / 672", "ratio min / cauchy / fisher", "ratio 48 / 288"))
    for d, r in res["datasets"].items():
        a, q = r["ap"], r["ratio_to_oracle"]
        print("%-12s %6s %8.4f | %.4f %.4f %.4f %.4f | %.2f / %.2f / %.2f       | %.2f / %.2f" % (
            d, r["oracle_window"], a[f"fixed{r['oracle_window']}"], a["fixed48"], a["fixed96"], a["fixed288"], a["fixed672"],
            q["mw_min"], q["mw_cauchy"], q["mw_fisher"], q["fixed48"], q["fixed288"]))
    print("passes:", passes, "decision:", decision)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--extract"]:
        extract(Path(sys.argv[2]))
    else:
        check()
