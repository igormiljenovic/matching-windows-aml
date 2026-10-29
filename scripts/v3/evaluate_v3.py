"""Evaluate v3 (frozen v2 detector + structural comparison) on one dataset, once.

Frozen comparisons (fixed before the v3 evaluation datasets are run):
  Q1  does the structure add to v2?        v3 (nested) vs v2 (nested)
  Q2  do the three levels matter?          v3 (nested) vs v3 (flat: flat null for both parts)
  Q3  does v3 beat unsupervised baselines? v3 vs the best of MIDAS-R, isolation forest, FlowScope
Each question is answered twice, by AUPRC (ranking quality) and by recall at a budget of 1% of
the test rows (what a review team with a fixed capacity finds); the pilot suggested that the structure
helps mainly the second.
Primary score: v3 = -log p_v2 - log p_struct (Fisher), p_struct = min(1, 2 min(p_sender, p_receiver)) of
the account-day structural p-values (nna.scoring.structural). Metrics on the test period: AUPRC, recall at
1% of test transactions, precision at 100 / 1000, per-typology attempt detection at 1%, account-level
AUPRC, BH alerts at q = 0.1 (Cauchy combination of p_v2 and p_struct, valid under dependence).
Paired bootstrap: 1000 replicates, clusters = laundering attempt (sender for normal / unattributed rows).

Usage: bash scripts/run.sh scripts/v3/evaluate_v3.py --dataset HI-Large-s1
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from nna.data import registry
from nna.eval.bootstrap import paired_bootstrap
from nna.eval.protocol import DAY, period_of, precision_at_k, recall_at_budget, typology_recall
from nna.scoring.combine import acat, bh

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "results"
OUT = R / "v3" / "eval"
PRIMARY = "dbl_fisher_wo_fans"
N_BOOT = 1000


def metrics(y: np.ndarray, s: np.ndarray) -> dict:
    s = np.nan_to_num(np.asarray(s, dtype=np.float64), nan=0.0, posinf=1e300)
    return {"auprc": float(average_precision_score(y, s)), "r@1%": recall_at_budget(y, s, 0.01),
            "p@100": precision_at_k(y, s, 100), "p@1000": precision_at_k(y, s, 1000)}


def boot_recall(y: np.ndarray, scores: dict[str, np.ndarray], clusters: np.ndarray, pairs: list[tuple[str, str]],
                n_boot: int = N_BOOT, seed: int = 0, frac: float = 0.01) -> dict:
    """Paired cluster bootstrap of recall at a fixed budget: each method's top `frac` rows are fixed on the
    full data, replicates reweight clusters (same draws as nna.eval.bootstrap)."""
    _, inv = np.unique(clusters, return_inverse=True)
    n_c = inv.max() + 1
    k = max(1, int(round(frac * len(y))))
    top = {}
    for m, s in scores.items():
        s = np.nan_to_num(np.asarray(s, dtype=np.float64), nan=0.0, posinf=1e300) + np.random.default_rng(0).uniform(0, 1e-9, len(s))
        flag = np.zeros(len(y), dtype=bool); flag[np.argpartition(-s, k - 1)[:k]] = True
        top[m] = flag
    rng = np.random.default_rng(seed)
    reps = {m: np.empty(n_boot) for m in scores}
    yf = y.astype(np.float64)
    for b in range(n_boot):
        w = np.bincount(rng.integers(0, n_c, n_c), minlength=n_c).astype(np.float64)[inv] * yf
        tot = w.sum()
        for m in scores:
            reps[m][b] = w[top[m]].sum() / tot if tot > 0 else 0.0
    out = {}
    for a, c in pairs:
        d = reps[a] - reps[c]
        out[f"{a} - {c}"] = {"mean": float(d.mean()), "ci": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))]}
    return out


def struct_p(test: pl.DataFrame, null: str, name: str) -> np.ndarray:
    s = pl.read_parquet(R / f"v3/struct/{name}_{null}.parquet", columns=["a", "day", "p_struct"])
    t = (test.select("rid", "src", "dst", "day")
         .join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    p = np.minimum(1.0, 2 * np.minimum(t["p1"].fill_null(1.0).to_numpy(), t["p2"].fill_null(1.0).to_numpy()))
    return np.clip(p, 1e-300, 1.0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True, choices=list(registry.DATASETS))
    ap.add_argument("--final", action="store_true", help="required for held-out datasets")
    args = ap.parse_args()
    name = args.dataset
    registry.guard_labels(name, args.final)
    OUT.mkdir(parents=True, exist_ok=True)
    df, spec = registry.load(name)
    df = df.filter(pl.col("src") != pl.col("dst"))
    p = registry.periods_for(df)
    test = (df.with_row_index("rid").with_columns((pl.col("t") // DAY).cast(pl.Int32).alias("day"),
                                                  period_of(pl.col("t"), p).alias("period"))
            .filter(pl.col("period") == "test").drop("period"))
    del df

    def v2(null: str) -> tuple[np.ndarray, np.ndarray]:
        tag = "metis64" if null == "metis" else "flat"
        e = pl.read_parquet(R / f"exp_ensemble/{name}_{tag}_R20/scores_test.parquet", columns=["t", "src", PRIMARY, f"{PRIMARY}_p"])
        if len(e) != len(test) or not ((e["t"] == test["t"]) & (e["src"] == test["src"])).all():
            raise ValueError(f"{name}: v2 {null} scores do not align with the test rows")
        return e[PRIMARY].to_numpy(), np.clip(np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy(), nan=1.0), 1e-300, 1.0)

    s2m, p2m = v2("metis"); s2f, p2f = v2("flat")
    psm = struct_p(test, "metis", name); psf = struct_p(test, "flat", name)
    scores = {"v2": s2m, "v2_flat": s2f, "struct": -np.log(psm), "struct_flat": -np.log(psf),
              "v3": -np.log(p2m) - np.log(psm), "v3_flat": -np.log(p2f) - np.log(psf)}
    base = pl.read_parquet(R / f"exp_nested/{name}_metis64_w48/scores.parquet", columns=["t", "src", "midas_r", "iforest"])
    base = base.filter(period_of(pl.col("t"), p) == "test")
    if len(base) == len(test):
        scores["midas_r"] = base["midas_r"].to_numpy(); scores["iforest"] = base["iforest"].to_numpy()
    fs = R / f"exp_flowscope/{name}/scores.parquet"
    if fs.exists():
        f = pl.read_parquet(fs).filter(period_of(pl.col("t"), p) == "test")
        if len(f) == len(test):
            scores["flowscope"] = np.maximum(f["flowscope_b10"].to_numpy(), f["flowscope_b50"].to_numpy())
    baselines = [b for b in ("midas_r", "iforest", "flowscope") if b in scores]

    res = {"dataset": name, "level": spec.label_level, "periods": [p.burn_in_end, p.val_end, p.test_end]}
    if spec.label_level == "tx":
        y = test["label"].to_numpy()
        att = test["attempt"].fill_null(-1).to_numpy().astype(np.int64)
        src = test["src"].to_numpy().astype(np.int64)
        clusters = np.where((y == 1) & (att >= 0), att, src.max() + 1 + src)
        ev = scores
        res["tx"] = {k: metrics(y, v) for k, v in scores.items()}
        pv3 = np.clip(0.5 - np.arctan(acat(np.column_stack([p2m, psm]))) / np.pi, 1e-300, 1.0)
        res["bh_q0.1"] = {k: {"alerts": int(r.sum()), "true": int(y[r].sum())}
                          for k, v in (("v2", p2m), ("v3", pv3)) for r in [bh(v, 0.1)]}
        t2 = test.with_columns(*[pl.Series(k, np.nan_to_num(v, posinf=1e300)) for k, v in scores.items()])
        if t2["pattern"].drop_nulls().len() > 0:
            res["typology"] = typology_recall(t2.drop("rid", "day"), ["v2", "v3", "v3_flat", "struct"], "test", 0.01, p).to_dicts()
        acc = pl.concat([t2.select(pl.col("src").alias("id"), "label", *scores), t2.select(pl.col("dst").alias("id"), "label", *scores)])
        acc = acc.group_by("id").agg(pl.col("label").max(), *[pl.col(c).max() for c in scores])
        res["account"] = {k: metrics(acc["label"].to_numpy(), acc[k].to_numpy()) for k in scores}
    else:  # account-level labels: an account's score is the maximum over its test transactions
        t2 = test.select("src", "dst").with_columns(*[pl.Series(k, np.nan_to_num(v, posinf=1e300)) for k, v in scores.items()])
        acc = pl.concat([t2.select(pl.col("src").alias("id"), *scores), t2.select(pl.col("dst").alias("id"), *scores)])
        acc = acc.group_by("id").agg(*[pl.col(c).max() for c in scores])
        lab = registry.account_labels(name)
        acc = acc.join(lab.select("id", pl.col("label").alias("_y")), on="id", how="left").with_columns(pl.col("_y").fill_null(0))
        y = acc["_y"].to_numpy(); clusters = acc["id"].to_numpy()
        ev = {k: acc[k].to_numpy() for k in scores}
        res["account"] = {k: metrics(y, v) for k, v in ev.items()}
    res["positives"] = int(y.sum()); res["n"] = int(len(y))
    level = "tx" if spec.label_level == "tx" else "account"
    best = max(baselines, key=lambda b: res[level][b]["auprc"]) if baselines else None
    comp = {k: ev[k] for k in dict.fromkeys(["v3", "v2", "v3_flat"] + ([best] if best else []))}
    bs = paired_bootstrap(y, {k: np.nan_to_num(v, nan=0.0, posinf=1e300) for k, v in comp.items()}, clusters, n_boot=N_BOOT)
    res["best_baseline"] = best
    res["ci"] = {k: v["ci"] for k, v in bs["methods"].items()}
    res["diff"] = {k: v for k, v in bs["diffs"].items()}
    pairs = [("v3", "v2"), ("v3", "v3_flat")] + ([("v3", best)] if best else [])
    br = boot_recall(y, comp, clusters, pairs)
    res["diff_recall@1%"] = br
    res["answers"] = {
        "Q1_structure_adds": bs["diffs"]["v3 - v2"]["ci"][0] > 0,
        "Q2_nesting_matters": bs["diffs"]["v3 - v3_flat"]["ci"][0] > 0,
        "Q3_beats_best_baseline": bool(best) and bs["diffs"][f"v3 - {best}"]["ci"][0] > 0,
        "Q1_recall": br["v3 - v2"]["ci"][0] > 0,
        "Q2_recall": br["v3 - v3_flat"]["ci"][0] > 0,
        "Q3_recall": bool(best) and br[f"v3 - {best}"]["ci"][0] > 0,
    }
    (OUT / f"{name}.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k not in ("typology",)}, indent=1))


if __name__ == "__main__":
    main()
