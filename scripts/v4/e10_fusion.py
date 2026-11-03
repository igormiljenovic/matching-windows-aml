"""E10 (docs/PLAN_v4.md): can lists be combined so that a strong channel is not diluted? Validation periods only.

The post-hoc analyses and E1 show that each generator shows laundering in a different channel: SAML-D in counterparty
choice, TransXion and Tide in chains, AMLGentex in fan-in, and that Fisher combination dilutes such a channel. The plain
two-tier list (B2 of the plan) already looks better than v2 or v3 alone on the IBM validation periods. This compares rank-based
combinations, which need no calibration of their inputs. The list of methods is fixed in METHODS below before any result.

Reciprocal rank fusion (Cormack et al., SIGIR 2009): score = sum_k 1 / (c + rank_k), c = 60. It rewards rows that are high in
several lists. Ranks over the whole period, ties share the best rank. Labels are used only to measure.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e10_fusion.py [--suffix S] [DATASET ...]
Output: results/v4/e10/fusion<S>.json and tables on stdout.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
from scipy.stats import rankdata
from sklearn.metrics import average_precision_score

from nna.eval.protocol import DAY
from nna.scoring.combine import acat

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
C = 60.0
FAMILIES = {"IBM": ["HI-Small", "LI-Small", "HI-Medium", "LI-Medium"], "IBM-Large": ["HI-Large-full", "LI-Large-full"], "TransXion": ["TransXion"], "SAML-D": ["SAML-D"], "Tide": ["Tide-HI", "Tide-LI"],
            "AMLGentex": ["AMLGentex-100k-s0-shuf", "AMLGentex-100k-s1-shuf"]}
SLOW = ["HI-Small-f6", "LI-Small-f6", "HI-Medium-f6", "LI-Medium-f6"]
LARGE = ["HI-Large-full", "LI-Large-full"]
CORE = ["v2", "struct", "chain", "s_choice"]
FANS = CORE + ["fan_in", "fan_out"]
ALL = FANS + ["s_local_novel", "midas_r"]
METHODS = ["v2", "v3", "struct", "tier_100", "tier_1000", "tier_10000", "rrf_v2_v3", "rrf_v2_struct", "rrf_core", "rrf_fans", "rrf_all", "minrank_core", "minrank_all", "cauchy_core", "cauchy_all"]


def locate(name: str) -> tuple[Path, Path, Path | None]:
    nested = R / f"exp_nested/{name}_metis64_w48/scores.parquet"
    if name in SLOW:
        return R / f"exp_ensemble/{name}_metis64_R20/scores_val.parquet", R / f"v4/e2/struct/{name}_metis.parquet", nested
    if name in LARGE:
        return R / f"exp_ensemble/{name}_metis64_R20/scores_val.parquet", R / f"v4/e3/struct/{name}_metis.parquet", nested
    return R / f"exp_ensemble/{name}_metis64_R20_e0/scores_val.parquet", R / f"v3/struct/{name}_metis.parquet", nested


def load(name: str) -> tuple[np.ndarray, dict[str, np.ndarray], np.ndarray]:
    f_scores, f_struct, f_nested = locate(name)
    e = pl.read_parquet(f_scores, columns=["t", "src", "dst", "label", "attempt", PRIMARY, f"{PRIMARY}_p"])
    s = pl.read_parquet(f_struct, columns=["a", "day", "p_struct"])
    x = e.select("src", "dst", (pl.col("t") // DAY).cast(pl.Int32).alias("day")).with_row_index("rid")
    t = (x.join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    p2 = np.clip(np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0), 1e-300, 1.0)
    ps = np.clip(np.minimum(1.0, 2 * np.minimum(t["p1"].fill_null(1.0).to_numpy(), t["p2"].fill_null(1.0).to_numpy())), 1e-300, 1.0)
    ch = {"v2": np.nan_to_num(e[PRIMARY].to_numpy().astype(np.float64), nan=0.0, posinf=1e300), "struct": -np.log(ps), "v3": -np.log(p2) - np.log(ps)}
    if f_nested is not None and f_nested.exists():
        cols = ["t", "src", "chain", "s_choice", "fan_in", "fan_out", "s_local_novel", "midas_r"]
        n = pl.read_parquet(f_nested, columns=cols).filter((pl.col("t") >= e["t"].min()) & (pl.col("t") <= e["t"].max()))
        if n.height != e.height or not ((n["t"] == e["t"]) & (n["src"] == e["src"])).all():
            raise ValueError(f"{name}: the rows of exp_nested do not align")
        for c in cols[2:]:
            ch[c] = np.nan_to_num(n[c].fill_null(0).to_numpy().astype(np.float64), nan=0.0, posinf=1e300)
    return e["label"].to_numpy().astype(np.int8), ch, e["attempt"].to_numpy()


def ranks(s: np.ndarray) -> np.ndarray:
    return rankdata(-s, method="min")


def combine(method: str, ch: dict[str, np.ndarray], rk: dict[str, np.ndarray]) -> np.ndarray | None:
    """A score per row, higher first, or None if a channel is missing."""
    if method in ("v2", "v3", "struct"):
        return ch[method]
    if method.startswith("tier_"):
        k = int(method.split("_")[1])
        top = rk["v2"] <= k
        return np.where(top, 2.0 + 1.0 / rk["v2"], 1.0 / (1.0 + rk["v3"]))
    names = {"rrf_v2_v3": ["v2", "v3"], "rrf_v2_struct": ["v2", "struct"], "rrf_core": CORE, "rrf_fans": FANS, "rrf_all": ALL, "minrank_core": CORE, "minrank_all": ALL, "cauchy_core": CORE, "cauchy_all": ALL}[method]
    if any(n not in ch for n in names):
        return None
    if method.startswith("rrf"):
        return sum(1.0 / (C + rk[n]) for n in names)
    if method.startswith("minrank"):
        return -np.min(np.column_stack([rk[n] for n in names]), axis=1).astype(np.float64)
    u = np.column_stack([rk[n] / (len(rk[n]) + 1.0) for n in names])
    return acat(u)


def metrics(y: np.ndarray, s: np.ndarray) -> dict:
    order = np.lexsort((np.arange(len(s)), -s))
    pos = np.empty(len(s), dtype=np.int64)
    pos[order] = np.arange(len(s))
    k = max(1, int(round(0.01 * len(y))))
    return {"auprc": float(average_precision_score(y, -pos.astype(np.float64))), "p@100": float(y[pos < 100].mean()), "p@1000": float(y[pos < 1000].mean()), "r@1%": float(y[pos < k].sum() / max(1, y.sum()))}


def main() -> None:
    args = sys.argv[1:]
    suffix = ""
    if args[:1] == ["--suffix"]:
        suffix, args = args[1], args[2:]
    names = args or [n for f in FAMILIES.values() for n in f] + SLOW
    rows = {}
    for n in names:
        if not (locate(n)[0].exists() and locate(n)[1].exists()):
            print(f"-- {n}: not available yet")
            continue
        y, ch, _ = load(n)
        rk = {c: ranks(v) for c, v in ch.items()}
        rows[n] = {"rate": float(y.mean()), "positives": int(y.sum()), "methods": {}}
        for m in METHODS:
            s = combine(m, ch, rk)
            if s is not None:
                rows[n]["methods"][m] = metrics(y, s)
    out = R / "v4" / "e10"
    out.mkdir(parents=True, exist_ok=True)

    for key, title in (("auprc", "AUPRC"), ("p@100", "P@100"), ("r@1%", "R@1%")):
        print(f"\n{title} on validation")
        print("%-15s" % "method" + "".join("%11s" % n[:10] for n in rows))
        for m in METHODS:
            print("%-15s" % m + "".join(("%11.4f" % rows[n]["methods"][m][key]) if m in rows[n]["methods"] else "%11s" % "-" for n in rows))

    # the rule of the plan: mean relative AUPRC with equal weight per family; relative to the best method of each dataset
    summary = {}
    for m in METHODS:
        fam = []
        for f, ds in FAMILIES.items():
            ds = [d for d in ds if d in rows and m in rows[d]["methods"]]
            if ds:
                fam.append(float(np.mean([rows[d]["methods"][m]["auprc"] / max(x["auprc"] for x in rows[d]["methods"].values()) for d in ds])))
        summary[m] = {"mean_relative_auprc": float(np.mean(fam)) if fam else None, "families": len(fam)}
    print("\nmean relative AUPRC over families (1 = the best method on every dataset)")
    for m, v in sorted(summary.items(), key=lambda kv: -(kv[1]["mean_relative_auprc"] or 0)):
        print("%-15s %.3f (%d families)" % (m, v["mean_relative_auprc"] or 0, v["families"]))
    (out / f"fusion{suffix}.json").write_text(json.dumps({"rows": rows, "summary": summary}, indent=1))


if __name__ == "__main__":
    main()
