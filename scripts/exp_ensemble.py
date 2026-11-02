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
# frozen-v1 primary (2026-10-21): Fisher, null-ensemble calibration. Repair candidates (single repair
# iteration, docs/PREREGISTRATION.md) use "double" calibration: p = max(p_null_ensemble, p_observed),
# where p_observed calibrates against the observed traffic of the preceding REF_DAYS days.
PRIMARY = "dbl_fisher_wo_fans"  # frozen-v2 (2026-10-21), chosen by the pre-registered repair rule
REF_DAYS = 3
COMBOS = {  # name -> (components, method, families, calibration)
    "ens_fisher": (COMPONENTS, "fisher", None, "null"),
    "ens_chain": (["chain"], "fisher", None, "null"),
    "ens_structure_only": (["cons", "chain", "fan_out", "fan_in"], "fisher", None, "null"),
    "ens_choice_only": (["s_choice"], "fisher", None, "null"),
    **{f"ens_wo_{c}": ([x for x in COMPONENTS if x != c], "fisher", None, "null") for c in COMPONENTS},
    "dbl_fisher": (COMPONENTS, "fisher", None, "double"),
    "dbl_fisher_wo_fan_out": ([c for c in COMPONENTS if c != "fan_out"], "fisher", None, "double"),
    "dbl_fisher_wo_fans": (["cons", "chain", "s_choice"], "fisher", None, "double"),
    "dbl_omni": (COMPONENTS, "omnibus", [["cons", "chain"], ["fan_out", "fan_in", "s_choice"]], "double"),
}
POOL_CAP = 1_000_000  # calibration rows per day (uniform subsample; keeps memory bounded)


def _p(ref: np.ndarray, X: np.ndarray) -> np.ndarray:
    return np.column_stack([conformal_p(ref[:, j], X[:, j]) for j in range(X.shape[1])])


def _stat(P: np.ndarray, comps: list[str], method: str, fams, P_cal: np.ndarray) -> np.ndarray:
    if method == "omnibus":
        fam = [[comps.index(c) for c in f] for f in fams]
        return omnibus(P_cal, P, fam)[1]
    return fisher(P)


def ensemble_calibrate(real: pl.DataFrame, ens: list[pl.DataFrame], days: list[int], seed: int = 0) -> dict:
    """Day-matched calibration. Returns name -> (statistic, p-value, held-out member p-values) for every
    combination in COMBOS, plus per-component null-ensemble p-values of the real rows under "_comp"."""
    rng = np.random.default_rng(seed)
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
        ref_idx = np.nonzero((rday >= dd - REF_DAYS) & (rday < dd))[0]
        if len(ref_idx) > POOL_CAP:
            ref_idx = rng.choice(ref_idx, POOL_CAP, replace=False)
        ref = Xr[ref_idx]
        # null-ensemble p-values
        pc, pr, ph, pf = _p(cal, cal), _p(cal, Xr[m]), _p(cal, held), _p(cal, ref)
        comp_p[m] = pr
        # double calibration: also extreme relative to the observed traffic of the preceding days
        if len(ref) >= 100:
            dc, dr, dh, dref = (np.maximum(pc, _p(ref, cal)), np.maximum(pr, _p(ref, Xr[m])),
                                np.maximum(ph, _p(ref, held)), np.maximum(pf, _p(ref, ref)))
        else:
            dc, dr, dh, dref = pc, pr, ph, pf
        for name, (comps, method, fams, calib) in COMBOS.items():
            idx = [COMPONENTS.index(c) for c in comps]
            if calib == "null":
                t_cal = _stat(pc[:, idx], comps, method, fams, pc[:, idx])
                t_real = _stat(pr[:, idx], comps, method, fams, pc[:, idx])
                t_held = _stat(ph[:, idx], comps, method, fams, pc[:, idx])
                p_real, p_held = conformal_p(t_cal, t_real), conformal_p(t_cal, t_held)
            else:
                t_cal = _stat(dc[:, idx], comps, method, fams, dc[:, idx])
                t_ref = _stat(dref[:, idx], comps, method, fams, dc[:, idx])
                t_real = _stat(dr[:, idx], comps, method, fams, dc[:, idx])
                t_held = _stat(dh[:, idx], comps, method, fams, dc[:, idx])
                p_real = np.maximum(conformal_p(t_cal, t_real), conformal_p(t_ref, t_real) if len(ref) >= 100 else 0)
                p_held = np.maximum(conformal_p(t_cal, t_held), conformal_p(t_ref, t_held) if len(ref) >= 100 else 0)
            out[name][0][m] = t_real
            out[name][1][m] = p_real
            out[name][2].append(p_held)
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
    ap.add_argument("--no-fans", action="store_true", help="skip fan components (memory; not used by frozen-v2)")
    ap.add_argument("--save-val", action="store_true", help="also write scores_val.parquet (v4 development only)")
    ap.add_argument("--region-seed", type=int, default=0, help="partition seed (robustness study; frozen value 0)")
    ap.add_argument("--ensemble-seed", type=int, default=0, help="offset of the member seeds (robustness study; frozen value 0)")
    args = ap.parse_args()
    registry.guard_labels(args.dataset, args.final)

    window = int(args.window_hours * 60)
    df, spec = registry.load(args.dataset)
    df = df.filter(pl.col("src") != pl.col("dst"))
    p = registry.periods_for(df)
    n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
    region = build_regions(df, n_acc, p, args.regions, args.k, seed=args.region_seed)
    fitted = fit_null(df, region, p, kappa=args.kappa, beta=args.beta, online=args.online)
    timings = {}

    t0 = time.perf_counter()
    real = nested_scores(df, region, n_acc, fitted, window=window, fans=not args.no_fans)
    timings["score_real"] = time.perf_counter() - t0
    keep = ["t", "src", "dst", "label", "pattern", "attempt", *COMPONENTS]
    real = real.select(keep)

    ens = []
    for r in range(args.members):
        t0 = time.perf_counter()
        rng_sub = np.random.default_rng(2000 + r + args.ensemble_seed)
        sim = simulate_stream(df, region, alpha=fitted.alpha_daily if args.online else fitted.alpha,
                              kappa=args.kappa, beta=args.beta,
                              fmt_mu=fitted.fmt_mu, fmt_sigma=fitted.fmt_sigma, seed=1000 + r + args.ensemble_seed)
        timings[f"simulate_{r}"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        s = nested_scores(sim, region, n_acc, fitted, window=window, fans=not args.no_fans)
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
    if args.save_val:  # the v4 development data; everything above is unchanged by this flag
        real.filter(period_of(pl.col("t"), p) == "val").select(
            "t", "src", "dst", "label", "pattern", "attempt", *COMBOS, f"{PRIMARY}_p").write_parquet(out / "scores_val.parquet")
    (out / "run.json").write_text(json.dumps({"args": vars(args), "timings": timings, "alpha": fitted.alpha,
                                              "alpha_in": fitted.alpha_in}, indent=2))
    print("runtime (s):", {k: round(v, 1) for k, v in timings.items()})


if __name__ == "__main__":
    main()
