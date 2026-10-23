"""Evaluate the pre-registered criteria K1-K7 on the final frozen benchmark (docs/PREREGISTRATION.md).

Reads results/exp_nested/<D>_metis64_w48 (baselines, lean run), results/exp_ensemble/<D>_<null>_R20
(primary score and variants) and results/exp_flowscope/<D>; writes results/final/report.md and
results/final/criteria.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl

from nna.data import registry
from nna.eval.bootstrap import paired_bootstrap
from nna.eval.protocol import period_of

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
PRIMARY = "dbl_fisher_wo_fans"  # frozen-v2
BASELINES = ["midas_r", "iforest", "flowscope_b10", "flowscope_b50"]
COMPONENTS = ["cons", "chain", "fan_out", "fan_in", "s_choice"]
DEV = ["HI-Small", "LI-Small", "TransXion"]
N_BOOT = 200


def test_rows(path: Path, cols: list[str], p) -> pl.DataFrame:
    df = pl.read_parquet(path)
    return df.filter(period_of(pl.col("t"), p) == "test").select("t", "src", "dst", "label", *[c for c in cols if c in df.columns])


def load_scores(name: str) -> tuple[pl.DataFrame, object]:
    """Test-period rows with all scores aligned (same row order in every script)."""
    df, spec = registry.load(name)
    p = registry.periods_for(df.filter(pl.col("src") != pl.col("dst")))
    base = test_rows(R / f"exp_nested/{name}_metis64_w48/scores.parquet", ["midas_r", "iforest"], p)
    parts = [base]
    fs = R / f"exp_flowscope/{name}/scores.parquet"
    if fs.exists():
        parts.append(test_rows(fs, ["flowscope_b10", "flowscope_b50"], p).drop("t", "src", "dst", "label"))
    for null, tag in (("metis64", ""), ("flat", "_flat"), ("hash64", "_hash")):
        f = R / f"exp_ensemble/{name}_{null}_R20/scores_test.parquet"
        if f.exists():
            e = pl.read_parquet(f)
            keep = [c for c in e.columns if c.startswith(("ens_", "dbl_")) and not c.endswith("_p")]
            if tag:
                keep = [PRIMARY]
            parts.append(e.select([pl.col(c).alias(c + tag) for c in keep]))
    lens = {len(x) for x in parts}
    if len(lens) != 1:
        raise ValueError(f"{name}: misaligned score files {lens}")
    return pl.concat(parts, how="horizontal"), spec


def to_accounts(d: pl.DataFrame, cols: list[str], name: str) -> tuple[np.ndarray, dict, np.ndarray]:
    acc = pl.concat([d.select(pl.col("src").alias("id"), *cols), d.select(pl.col("dst").alias("id"), *cols)])
    acc = acc.group_by("id").agg(pl.col(cols).fill_null(0).max())
    lab = registry.account_labels(name)
    acc = acc.join(lab.select("id", pl.col("label").alias("_y")), on="id", how="left").with_columns(pl.col("_y").fill_null(0))
    return acc["_y"].to_numpy(), {c: acc[c].to_numpy() for c in cols}, acc["id"].to_numpy()


def evaluate_dataset(name: str) -> dict:
    d, spec = load_scores(name)
    if PRIMARY not in d.columns:
        raise FileNotFoundError(f"no ensemble scores for {name}")
    cols = [c for c in d.columns if c not in ("t", "src", "dst", "label")]
    if spec.label_level == "account":
        y, scores, clusters = to_accounts(d, cols, name)
    else:
        y = d["label"].to_numpy(); scores = {c: d[c].fill_null(0).to_numpy() for c in cols}; clusters = d["src"].to_numpy()
    base_present = [b for b in BASELINES if b in scores]
    point = {c: float(np.nan_to_num(0)) for c in cols}
    from sklearn.metrics import average_precision_score
    for c in cols:
        point[c] = float(average_precision_score(y, np.nan_to_num(scores[c], posinf=1e300)))
    best_base = max(base_present, key=lambda b: point[b])
    compare = {k: scores[k] for k in dict.fromkeys([PRIMARY, best_base, f"{PRIMARY}_flat", f"{PRIMARY}_hash"]) if k in scores}
    bs = paired_bootstrap(y, {k: np.nan_to_num(v, posinf=1e300) for k, v in compare.items()}, clusters, n_boot=N_BOOT)

    def diff(a, b):
        k = f"{a} - {b}" if f"{a} - {b}" in bs["diffs"] else None
        if k is None:
            return None
        return bs["diffs"][k]

    loo = {c: point.get(f"ens_wo_{c}") for c in COMPONENTS}  # leave-one-out under v1 calibration (diagnostic)
    loo_v2 = {"fan_out": point.get("dbl_fisher_wo_fan_out"), "fans": point.get("dbl_fisher_wo_fans"),
              "v1_primary": point.get("ens_fisher"), "dbl_all": point.get("dbl_fisher")}
    calib = None
    f = R / f"exp_ensemble/{name}_metis64_R20/calibration_test.csv"
    if f.exists():
        c = pl.read_csv(f)
        calib = {"p<=0.001_normal": float(c.filter(pl.col("alpha") == 0.001)["observed_normal"][0]),
                 "p<=0.01_normal": float(c.filter(pl.col("alpha") == 0.01)["observed_normal"][0])}
    fdr = None
    f = R / f"exp_ensemble/{name}_metis64_R20/fdr_test.csv"
    if f.exists() and spec.label_level == "tx":
        r = pl.read_csv(f).filter(pl.col("q") == 0.1).row(0, named=True)
        fdr = {"alerts": r["alerts"], "precision": r["precision"]}
    run = json.loads((R / f"exp_nested/{name}_metis64_w48/run.json").read_text())
    return {
        "dataset": name, "role": spec.role, "heldout": spec.heldout, "level": spec.label_level,
        "positives": int(y.sum()), "n": int(len(y)), "auprc": point, "best_baseline": best_base,
        "ci": bs["methods"], "vs_best_baseline": diff(PRIMARY, best_base),
        "vs_flat": diff(PRIMARY, f"{PRIMARY}_flat"), "vs_hash": diff(PRIMARY, f"{PRIMARY}_hash"),
        "leave_one_out": loo, "v2_variants": loo_v2, "calibration": calib, "bh_q0.1": fdr,
        "throughput_tx_per_s": run["timings"]["n_transactions"] / run["timings"]["scoring_total"],
        "n_transactions": run["timings"]["n_transactions"],
    }


def criteria(results: list[dict]) -> dict:
    main = [r for r in results if r["role"] == "main" and r["heldout"]]
    def sig_pos(x):
        return bool(x and x["ci"][0] > 0)
    k1 = [sig_pos(r["vs_best_baseline"]) for r in main]
    k2 = [sig_pos(r["vs_flat"]) and sig_pos(r["vs_hash"]) for r in main]
    k3 = [bool(r["calibration"] and 0.0005 <= r["calibration"]["p<=0.001_normal"] <= 0.002
               and (r["bh_q0.1"] is None or r["bh_q0.1"]["alerts"] == 0 or 1 - r["bh_q0.1"]["precision"] <= 0.15))
          for r in main]
    k5_big = [r for r in results if r["n_transactions"] >= 30e6]
    k6 = {}
    for c in COMPONENTS:
        helps = [r["auprc"]["ens_fisher"] > (r["leave_one_out"][c] or 0) for r in main if r["leave_one_out"][c] is not None]
        k6[c] = {"helps_on": int(sum(helps)), "of": len(helps)}
    rob = R / "dev_robustness.csv"
    k4 = None
    if rob.exists():
        d = pl.read_csv(rob).filter((pl.col("period") == "test") & (pl.col("score") == "nested"))
        base = d.filter(pl.col("variant") == "base").select("dataset", pl.col("auprc").alias("b"))
        seeds = d.filter(pl.col("variant").str.starts_with("seed")).join(base, on="dataset")
        k4 = float(((seeds["auprc"] / seeds["b"]) - 1).abs().max())
    return {
        "K1": {"pass": sum(k1) >= 0.8 * len(main), "detail": dict(zip([r["dataset"] for r in main], k1))},
        "K2": {"pass": sum(k2) >= 0.8 * len(main), "detail": dict(zip([r["dataset"] for r in main], k2))},
        "K3": {"pass": all(k3), "detail": dict(zip([r["dataset"] for r in main], k3))},
        "K4": {"pass": k4 is not None and k4 < 0.10, "max_seed_variation": k4,
               "note": "parameter sensitivity: see results/dev_robustness.csv"},
        "K5": {"pass": bool(k5_big) and all(r["throughput_tx_per_s"] >= 1e6 for r in k5_big),
               "detail": {r["dataset"]: r["throughput_tx_per_s"] for r in results}},
        "K6": {"pass": all(v["helps_on"] > v["of"] / 2 for v in k6.values()), "detail": k6},
        "K7": {"note": "process rule, applied during development"},
    }


def main() -> None:
    results = []
    for name in registry.DATASETS:
        try:
            results.append(evaluate_dataset(name))
            print(f"ok {name}")
        except FileNotFoundError as e:
            print(f"skip {name}: {e}")
    crit = criteria(results)
    out = R / "final"; out.mkdir(exist_ok=True)
    (out / "criteria.json").write_text(json.dumps({"criteria": crit, "datasets": results}, indent=2))
    lines = ["# Final benchmark (frozen-v2)\n", "| dataset | role | level | pos | ours (dbl_fisher_wo_fans) | 95% CI | best baseline | "
             "baseline AUPRC | diff CI | vs flat | vs hash |", "|" + "---|" * 11]
    for r in results:
        b = r["best_baseline"]; ci = r["ci"][PRIMARY]["ci"]
        dv = r["vs_best_baseline"]
        def fmt_ci(x):
            return "n/a" if not x else "[{:+.4f}, {:+.4f}]".format(*x["ci"])
        role = r["role"] + ("" if r["heldout"] else " (dev)")
        lines.append("| {} | {} | {} | {} | {:.4f} | [{:.4f}, {:.4f}] | {} | {:.4f} | {} | {} | {} |".format(
            r["dataset"], role, r["level"], r["positives"], r["auprc"][PRIMARY], ci[0], ci[1], b, r["auprc"][b],
            fmt_ci(dv), fmt_ci(r["vs_flat"]), fmt_ci(r["vs_hash"])))
    lines += ["", "## Criteria", "", "```", json.dumps(crit, indent=2), "```"]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
