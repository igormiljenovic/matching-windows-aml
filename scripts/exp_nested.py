"""Full nested model on IBM AMLworld: components, scale ablation, FDR alerts, baselines."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.ensemble import IsolationForest

from nna.baselines.midas import midas
from nna.data import registry
from nna.eval.protocol import DAY, evaluate, evaluate_accounts, period_of, typology_recall
from nna.pipeline import (COMPONENTS, REF_WINDOW_HOURS, VARIANTS, add_rolling_combined, build_regions, fit_null,
                          nested_scores)
from nna.scoring.combine import bh

ROOT = Path(__file__).resolve().parents[1]


def isolation_forest(d: pl.DataFrame, t_end: int, seed: int = 0) -> np.ndarray:
    exprs = [pl.col("amount_usd").fill_nan(1.0).clip(lower_bound=1e-2).log(),
             pl.col("fmt").to_physical().cast(pl.Float64),
             pl.col("n_u").cast(pl.Float64).log1p(), pl.col("in_v").cast(pl.Float64).log1p(),
             pl.col("n_uv").cast(pl.Float64).log1p(), ((pl.col("t") % DAY) / 60.0)]
    if "currency" in d.columns:
        exprs.append(pl.col("currency").to_physical().cast(pl.Float64))
    feats = d.select(exprs).to_numpy()
    burn = (d["t"] < t_end).to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.choice(np.nonzero(burn)[0], size=min(200_000, int(burn.sum())), replace=False)
    m = IsolationForest(n_estimators=200, random_state=seed, n_jobs=-1).fit(feats[idx])
    return -m.score_samples(feats)


def report(d: pl.DataFrame, cols: list[str], spec, name: str, p, out: Path) -> None:
    acc = registry.account_labels(name) if spec.label_level == "account" else None
    for period in ("val", "test"):
        res = evaluate_accounts(d, cols, acc, period, p) if acc is not None else evaluate(d, cols, period, p=p)
        res.write_csv(out / f"metrics_{period}.csv")
        print(f"\nperiod={period} ({spec.label_level} level)"); print(res.with_columns(pl.col(pl.Float64).round(4)))
    if spec.label_level != "tx":
        return
    typ_cols = [c for c in ("midas_r", "structure_only", "choice_only", "nested") if c in cols]
    if typ_cols and d["pattern"].drop_nulls().len() > 0:
        typ = typology_recall(d, typ_cols, "test", 0.01, p)
        typ.write_csv(out / "typology_test.csv")
        print("\nattempt detection at 1% budget (test):")
        print(typ.pivot(on="score", index="pattern", values="attempt_det").with_columns(pl.col(pl.Float64).round(3)))
    test = d.filter(period_of(pl.col("t"), p) == "test")
    if "nested_p" not in test.columns:
        return
    y = test["label"].to_numpy()
    fdr = pl.DataFrame([{"q": q, "alerts": int(r.sum()), "precision": float(y[r].mean()) if r.any() else 0.0,
                         "recall": float(y[r].sum() / max(1, y.sum()))}
                        for q in (0.01, 0.05, 0.1) for r in [bh(test["nested_p"].fill_null(1.0).to_numpy(), q)]])
    fdr.write_csv(out / "fdr_test.csv")
    attribution = (test.filter(pl.col("is_new") & (pl.col("label") == 1) & (pl.col("pattern").is_not_null()))
                   .group_by("pattern").agg(pl.col("s_local_novel", "s_regional", "s_global").mean()).sort("pattern"))
    attribution.write_csv(out / "attribution_test.csv")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", "--split", dest="dataset", default="HI-Small", choices=list(registry.DATASETS))
    ap.add_argument("--regions", default="metis", choices=["metis", "leiden", "hash", "flat"])
    ap.add_argument("--k", type=int, default=64)
    ap.add_argument("--window-hours", type=float, default=None,
                    help="window in hours (default 48; activity normalisation was rejected on development data)")
    ap.add_argument("--no-baselines", action="store_true")
    ap.add_argument("--amount-null", default="fmt", choices=["fmt", "account"])
    ap.add_argument("--seed", type=int, default=0, help="region partition seed")
    ap.add_argument("--kappa", type=float, default=50.0)
    ap.add_argument("--beta", type=float, default=0.5)
    ap.add_argument("--tag", default="", help="suffix of the result directory")
    ap.add_argument("--online", action="store_true", help="daily re-estimation of novelty parameters")
    ap.add_argument("--lean", action="store_true", help="components and baselines only (no rolling variants)")
    ap.add_argument("--final", action="store_true", help="frozen evaluation (allowed on held-out datasets)")
    ap.add_argument("--no-fans", action="store_true", help="skip fan components (v4 development, windows of E11); off is the frozen behaviour")
    args = ap.parse_args()
    registry.guard_labels(args.dataset, args.final)

    df, spec = registry.load(args.dataset)
    df = df.filter(pl.col("src") != pl.col("dst"))
    p = registry.periods_for(df)
    window = int(args.window_hours * 60) if args.window_hours else int(REF_WINDOW_HOURS * 60)
    n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
    timings: dict[str, float] = {}

    t0 = time.perf_counter()
    region = build_regions(df, n_acc, p, args.regions, args.k, seed=args.seed)
    timings["regions"] = time.perf_counter() - t0
    fitted = fit_null(df, region, p, kappa=args.kappa, beta=args.beta, online=args.online)
    d = nested_scores(df, region, n_acc, fitted, window=window, timings=timings, amount_null=args.amount_null, fans=not args.no_fans)
    timings["n_transactions"] = d.height
    timings["scoring_total"] = sum(timings[k] for k in ("choice", "conservation+chains", "fans"))
    if args.lean:
        d = d.select("t", "src", "dst", "label", "pattern", "attempt", "amount_usd", "fmt", "n_u", "in_v", "n_uv",
                     *COMPONENTS, "s_local_novel", "s_global", "s_regional", "chain_len", "on_cycle", "is_new",
                     *(["currency"] if "currency" in d.columns else []))
        cols = COMPONENTS + ["s_local_novel", "s_global", "s_regional"]
    else:
        for name, (comps, method) in VARIANTS.items():
            d = add_rolling_combined(d, comps, name, p, method)
        cols = COMPONENTS + ["s_local_novel", "s_global", "s_regional"] + list(VARIANTS)
    if not args.no_baselines:
        tick = (d["t"] // 60).to_numpy()
        t0 = time.perf_counter()
        d = d.with_columns(pl.Series("midas_r", midas(d["src"].to_numpy(), d["dst"].to_numpy(), tick)))
        timings["midas_r"] = time.perf_counter() - t0
        t0 = time.perf_counter()
        d = d.with_columns(pl.Series("iforest", isolation_forest(d, p.burn_in_end * DAY)))
        timings["iforest"] = time.perf_counter() - t0
        cols = ["midas_r", "iforest"] + cols

    wtag = f"w{int(window / 60)}" + ("" if args.amount_null == "fmt" else "_acct") + args.tag
    tag = f"{args.dataset}_{args.regions}{args.k if args.regions in ('metis', 'hash') else ''}_{wtag}"
    out = ROOT / "results" / "exp_nested" / tag
    out.mkdir(parents=True, exist_ok=True)
    pl.Config.set_tbl_rows(100); pl.Config.set_tbl_cols(20); pl.Config.set_tbl_width_chars(220)
    print(f"[{tag}] {p} window={window / 60:.1f}h alpha={fitted.alpha:.3f} | runtime (s):", {k: round(v, 1) for k, v in timings.items()})
    report(d, cols, spec, args.dataset, p, out)
    (out / "run.json").write_text(json.dumps({"args": vars(args), "periods": vars(p), "window_min": window, "timings": timings,
                                              "n_transactions": d.height, "alpha": fitted.alpha}, indent=2))
    d.filter(period_of(pl.col("t"), p).is_in(["val", "test"])).select(
        "t", "src", "dst", "label", "pattern", "attempt", *cols, *(["nested_p"] if "nested_p" in d.columns else []),
        "chain_len", "on_cycle"
    ).write_parquet(out / "scores.parquet")


if __name__ == "__main__":
    main()
