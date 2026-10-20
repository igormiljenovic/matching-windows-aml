"""Ensemble calibration: compare the observed stream with streams sampled from the nested null.

For every evaluation day D, the observed transactions are calibrated against the transactions
of day D in R synthetic streams (same senders, times and formats; counterparties and amounts drawn
from the null). Day matching keeps calibration valid under the drift of history-dependent scores,
and the synthetic streams contain no laundering, so p-values are not contaminated.

Reports ranking metrics, BH alerts, and the calibration of p-values on normal observed traffic
(how well the null model describes legitimate behaviour).
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import polars as pl

from nna.data import registry
from nna.eval.protocol import DAY, evaluate, evaluate_accounts, period_of, typology_recall
from nna.models.simulate import simulate_stream
from nna.pipeline import COMPONENTS, REF_WINDOW_HOURS, build_regions, family_index, fit_null, nested_scores
from nna.scoring.combine import bh, conformal_p, omnibus

ROOT = Path(__file__).resolve().parents[1]


def ensemble_calibrate(real: pl.DataFrame, ens: list[pl.DataFrame], comps: list[str], days: list[int]
                       ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(combined statistic, p-value) for real rows, and p-values of a held-out ensemble member."""
    rday = (real["t"] // DAY).to_numpy()
    Xr = real.select(comps).fill_null(0).to_numpy()
    T = np.full(len(real), np.nan); P = np.full(len(real), np.nan)
    held_p = []
    for dd in days:
        pool = [e.filter(pl.col("t") // DAY == dd).select(comps).fill_null(0).to_numpy() for e in ens]
        cal, held = np.vstack(pool[:-1]), pool[-1]
        k = cal.shape[1]
        fam = family_index(comps)
        pc = np.column_stack([conformal_p(cal[:, j], cal[:, j]) for j in range(k)])
        t_cal, _ = omnibus(pc, pc, fam)
        def stat(X):
            return omnibus(pc, np.column_stack([conformal_p(cal[:, j], X[:, j]) for j in range(k)]), fam)[1]
        m = rday == dd
        T[m] = stat(Xr[m]); P[m] = conformal_p(t_cal, T[m])
        held_p.append(conformal_p(t_cal, stat(held)))
    return T, P, np.concatenate(held_p) if held_p else np.array([])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", "--split", dest="dataset", default="HI-Small", choices=list(registry.DATASETS))
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--regions", default="metis", choices=["metis", "hash", "flat"])
    ap.add_argument("--k", type=int, default=64)
    ap.add_argument("--members", type=int, default=5)
    ap.add_argument("--window-hours", type=float, default=REF_WINDOW_HOURS)
    ap.add_argument("--kappa", type=float, default=50.0)
    ap.add_argument("--beta", type=float, default=0.5)
    args = ap.parse_args()
    registry.guard_labels(args.dataset, args.final)

    window = int(args.window_hours * 60)
    df, spec = registry.load(args.dataset)
    df = df.filter(pl.col("src") != pl.col("dst"))
    p = registry.periods_for(df)
    n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
    region = build_regions(df, n_acc, p, args.regions, args.k)
    fitted = fit_null(df, region, p)
    timings = {}

    t0 = time.perf_counter()
    real = nested_scores(df, region, n_acc, fitted, window=window)
    timings["score_real"] = time.perf_counter() - t0
    keep = ["t", "src", "dst", "label", "pattern", "attempt", *COMPONENTS]
    real = real.select(keep)

    ens = []
    for r in range(args.members):
        t0 = time.perf_counter()
        sim = simulate_stream(df, region, alpha=fitted.alpha, kappa=args.kappa, beta=args.beta,
                              fmt_mu=fitted.fmt_mu, fmt_sigma=fitted.fmt_sigma, seed=1000 + r)
        timings[f"simulate_{r}"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        s = nested_scores(sim, region, n_acc, fitted, window=window)
        timings[f"score_sim_{r}"] = time.perf_counter() - t0
        ens.append(s.filter(pl.col("t") >= p.burn_in_end * DAY).select("t", *COMPONENTS))

    days = [dd for dd in range(p.burn_in_end, p.test_end) if (real["t"] // DAY == dd).any()]
    T, P, held = ensemble_calibrate(real, ens, COMPONENTS, days)
    real = real.with_columns(pl.Series("nested_ens", T).fill_nan(None), pl.Series("nested_ens_p", P).fill_nan(None))
    comp_p = {}
    for c in COMPONENTS:  # per-component ensemble p-values (day matched)
        pc = np.full(real.height, np.nan)
        rday = (real["t"] // DAY).to_numpy(); x = real[c].fill_null(0).to_numpy()
        for dd in days:
            pool = np.concatenate([e.filter(pl.col("t") // DAY == dd)[c].fill_null(0).to_numpy() for e in ens])
            m = rday == dd; pc[m] = conformal_p(pool, x[m])
        comp_p[c] = pc

    tag = f"{args.dataset}_{args.regions}{args.k if args.regions != 'flat' else ''}_R{args.members}"
    out = ROOT / "results" / "exp_ensemble" / tag
    out.mkdir(parents=True, exist_ok=True)
    pl.Config.set_tbl_rows(60); pl.Config.set_tbl_width_chars(220)
    print(f"[{tag}] alpha={fitted.alpha:.3f} alpha_in={fitted.alpha_in:.3f}")

    acc = registry.account_labels(args.dataset) if spec.label_level == "account" else None
    for period in ("val", "test"):
        res = (evaluate_accounts(real, ["nested_ens"], acc, period, p) if acc is not None
               else evaluate(real, ["nested_ens"], period, p=p))
        res.write_csv(out / f"metrics_{period}.csv")
        print(f"period={period}:", res.select(pl.col("auprc", "auroc", "p@100", "p@1000", "r@1%").round(4)).to_dicts())

    test = real.with_columns(period_of(pl.col("t"), p).alias("period")).filter(pl.col("period") == "test")
    y = test["label"].to_numpy(); pt = test["nested_ens_p"].to_numpy()
    rows = []
    for q in (0.01, 0.05, 0.1, 0.2):
        rej = bh(pt, q)
        rows.append({"q": q, "alerts": int(rej.sum()), "precision": float(y[rej].mean()) if rej.any() else 0.0,
                     "recall": float(y[rej].sum() / y.sum())})
    fdr = pl.DataFrame(rows); fdr.write_csv(out / "fdr_test.csv")
    print("BH alerts on test (ensemble-calibrated):"); print(fdr)

    # calibration on normal traffic: P(p <= a) should be ~a if the null describes legitimate behaviour
    normal = pt[y == 0]
    rday = (real["t"] // DAY).to_numpy()
    test_normal = (rday >= p.val_end) & (rday < p.test_end) & (real["label"].to_numpy() == 0)
    calib = []
    for a in (1e-1, 1e-2, 1e-3, 1e-4):
        row = {"alpha": a, "observed_normal": float(np.mean(normal <= a)), "held_out_null": float(np.mean(held <= a))}
        for c in COMPONENTS:
            row[c] = float(np.mean(comp_p[c][test_normal] <= a))
        calib.append(row)
    calib = pl.DataFrame(calib); calib.write_csv(out / "calibration_test.csv")
    print("calibration on test (fraction of p-values <= alpha):"); print(calib)

    if spec.label_level == "tx" and real["pattern"].drop_nulls().len() > 0:
        typology_recall(real, ["nested_ens"], "test", 0.01, p).write_csv(out / "typology_test.csv")
    (out / "run.json").write_text(json.dumps({"args": vars(args), "timings": timings, "alpha": fitted.alpha,
                                              "alpha_in": fitted.alpha_in}, indent=2))
    print("runtime (s):", {k: round(v, 1) for k, v in timings.items()})


if __name__ == "__main__":
    main()
