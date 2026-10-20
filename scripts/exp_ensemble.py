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
from nna.pipeline import COMPONENTS, REF_WINDOW_HOURS, build_regions, fit_null, nested_scores
from nna.scoring.combine import bh, conformal_p, fisher, omnibus

ROOT = Path(__file__).resolve().parents[1]


# Combination variants evaluated on the same ensemble p-values: name -> (components, method, families)
# Frozen 2026-10-21 (docs/PREREGISTRATION.md): Fisher combination of the five components.
PRIMARY = "ens_fisher"
COMBOS = {
    "ens_fisher": (COMPONENTS, "fisher", None),
    "ens_omni": (COMPONENTS, "omnibus", [["cons", "chain"], ["fan_out", "fan_in", "s_choice"]]),
    "ens_chain": (["chain"], "fisher", None),
    "ens_structure_only": (["cons", "chain", "fan_out", "fan_in"], "fisher", None),
    "ens_choice_only": (["s_choice"], "fisher", None),
    **{f"ens_wo_{c}": ([x for x in COMPONENTS if x != c], "fisher", None) for c in COMPONENTS},
}
POOL_CAP = 1_000_000  # calibration rows per day (uniform subsample of the ensemble; keeps memory bounded)


def ensemble_calibrate(real: pl.DataFrame, ens: list[pl.DataFrame], days: list[int]) -> dict:
    """Day-matched ensemble calibration. Returns name -> (statistic, p-value, held-out member p-values)
    for every combination in COMBOS, plus per-component p-values of the real rows under key "_comp"."""
    rday = (real["t"] // DAY).to_numpy()
    Xr = real.select(COMPONENTS).fill_null(0).to_numpy()
    K = len(COMPONENTS)
    out = {n: [np.full(len(real), np.nan), np.full(len(real), np.nan), []] for n in COMBOS}
    comp_p = np.full((len(real), K), np.nan)
    by_day = []  # per member: day -> component matrix (split once; avoids re-filtering per day)
    for e in ens:
        X = e.select(COMPONENTS).fill_null(0).to_numpy(); dday = (e["t"] // DAY).to_numpy()
        order = np.argsort(dday, kind="stable"); ds = dday[order]
        uniq, start = np.unique(ds, return_index=True)
        end = np.append(start[1:], len(ds))
        by_day.append({int(u): X[order[a:b]] for u, a, b in zip(uniq, start, end)})
    empty = np.zeros((0, K))
    for dd in days:
        pool = [m.get(dd, empty) for m in by_day]
        if sum(len(x) for x in pool[:-1]) < 100:
            continue
        cal, held = np.vstack(pool[:-1]), pool[-1]
        m = rday == dd
        pc = np.column_stack([conformal_p(cal[:, j], cal[:, j]) for j in range(K)])
        pr = np.column_stack([conformal_p(cal[:, j], Xr[m][:, j]) for j in range(K)])
        ph = np.column_stack([conformal_p(cal[:, j], held[:, j]) for j in range(K)])
        comp_p[m] = pr
        for name, (comps, method, fams) in COMBOS.items():
            idx = [COMPONENTS.index(c) for c in comps]
            if method == "omnibus":
                fam = [[comps.index(c) for c in f] for f in fams]
                t_cal, t_real = omnibus(pc[:, idx], pr[:, idx], fam)
                t_held = omnibus(pc[:, idx], ph[:, idx], fam)[1]
            else:
                t_cal, t_real, t_held = fisher(pc[:, idx]), fisher(pr[:, idx]), fisher(ph[:, idx])
            out[name][0][m] = t_real
            out[name][1][m] = conformal_p(t_cal, t_real)
            out[name][2].append(conformal_p(t_cal, t_held))
    res = {n: (v[0], v[1], np.concatenate(v[2]) if v[2] else np.array([])) for n, v in out.items()}
    res["_comp"] = comp_p
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", "--split", dest="dataset", default="HI-Small", choices=list(registry.DATASETS))
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--regions", default="metis", choices=["metis", "hash", "flat"])
    ap.add_argument("--k", type=int, default=64)
    ap.add_argument("--members", type=int, default=20)
    ap.add_argument("--window-hours", type=float, default=REF_WINDOW_HOURS)
    ap.add_argument("--kappa", type=float, default=50.0)
    ap.add_argument("--beta", type=float, default=0.5)
    ap.add_argument("--tag", default="")
    ap.add_argument("--online", action="store_true", help="daily re-estimation of novelty parameters")
    args = ap.parse_args()
    registry.guard_labels(args.dataset, args.final)

    window = int(args.window_hours * 60)
    df, spec = registry.load(args.dataset)
    df = df.filter(pl.col("src") != pl.col("dst"))
    p = registry.periods_for(df)
    n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
    region = build_regions(df, n_acc, p, args.regions, args.k)
    fitted = fit_null(df, region, p, kappa=args.kappa, beta=args.beta, online=args.online)
    timings = {}

    t0 = time.perf_counter()
    real = nested_scores(df, region, n_acc, fitted, window=window)
    timings["score_real"] = time.perf_counter() - t0
    keep = ["t", "src", "dst", "label", "pattern", "attempt", *COMPONENTS]
    real = real.select(keep)

    ens = []
    for r in range(args.members):
        t0 = time.perf_counter()
        rng_sub = np.random.default_rng(2000 + r)
        sim = simulate_stream(df, region, alpha=fitted.alpha_daily if args.online else fitted.alpha,
                              kappa=args.kappa, beta=args.beta,
                              fmt_mu=fitted.fmt_mu, fmt_sigma=fitted.fmt_sigma, seed=1000 + r)
        timings[f"simulate_{r}"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        s = nested_scores(sim, region, n_acc, fitted, window=window)
        timings[f"score_sim_{r}"] = time.perf_counter() - t0
        s = s.filter(pl.col("t") >= p.burn_in_end * DAY).select(pl.col("t"), *[pl.col(c).cast(pl.Float32) for c in COMPONENTS])
        # keep at most POOL_CAP / members rows per day from each member (uniform subsample)
        per_member = max(1, POOL_CAP // args.members)
        day = (s["t"] // DAY).to_numpy()
        keep = np.zeros(len(day), dtype=bool)
        for dd in np.unique(day):
            idx = np.nonzero(day == dd)[0]
            keep[idx if len(idx) <= per_member else rng_sub.choice(idx, per_member, replace=False)] = True
        ens.append(s.filter(pl.Series(keep)))
        del sim, s

    days = [dd for dd in range(p.burn_in_end, p.test_end) if (real["t"] // DAY == dd).any()]
    cal = ensemble_calibrate(real, ens, days)
    real = real.with_columns(*[pl.Series(n, cal[n][0]).fill_nan(None) for n in COMBOS],
                             *[pl.Series(f"{n}_p", cal[n][1]).fill_nan(None) for n in COMBOS])
    comp_p = {c: cal["_comp"][:, j] for j, c in enumerate(COMPONENTS)}
    held = cal[PRIMARY][2]

    tag = f"{args.dataset}_{args.regions}{args.k if args.regions != 'flat' else ''}_R{args.members}{args.tag}"
    out = ROOT / "results" / "exp_ensemble" / tag
    out.mkdir(parents=True, exist_ok=True)
    pl.Config.set_tbl_rows(60); pl.Config.set_tbl_width_chars(220)
    print(f"[{tag}] alpha={fitted.alpha:.3f} alpha_in={fitted.alpha_in:.3f}")

    acc = registry.account_labels(args.dataset) if spec.label_level == "account" else None
    for period in ("val", "test"):
        res = (evaluate_accounts(real, list(COMBOS), acc, period, p) if acc is not None
               else evaluate(real, list(COMBOS), period, p=p))
        res.write_csv(out / f"metrics_{period}.csv")
        print(f"period={period}:"); print(res.select("score", pl.col("auprc", "auroc", "p@100", "p@1000", "r@1%").round(4)))

    test = real.with_columns(period_of(pl.col("t"), p).alias("period")).filter(pl.col("period") == "test")
    y = test["label"].to_numpy(); pt = test[f"{PRIMARY}_p"].to_numpy()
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
        typology_recall(real, list(COMBOS), "test", 0.01, p).write_csv(out / "typology_test.csv")
    real.filter(period_of(pl.col("t"), p) == "test").select(
        "t", "src", "dst", "label", "pattern", *COMBOS, f"{PRIMARY}_p").write_parquet(out / "scores_test.parquet")
    (out / "run.json").write_text(json.dumps({"args": vars(args), "timings": timings, "alpha": fitted.alpha,
                                              "alpha_in": fitted.alpha_in}, indent=2))
    print("runtime (s):", {k: round(v, 1) for k, v in timings.items()})


if __name__ == "__main__":
    main()
