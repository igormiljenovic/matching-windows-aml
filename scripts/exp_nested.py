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
from nna.data import ibm
from nna.eval.protocol import DAY, Periods, evaluate, period_of, typology_recall
from nna.pipeline import COMPONENTS, VARIANTS, add_rolling_combined, build_regions, fit_null, nested_scores
from nna.scoring.combine import bh

ROOT = Path(__file__).resolve().parents[1]


def isolation_forest(d: pl.DataFrame, t_end: int, seed: int = 0) -> np.ndarray:
    feats = d.select(
        pl.col("amount_usd").clip(lower_bound=1e-2).log(),
        pl.col("fmt").to_physical().cast(pl.Float64), pl.col("currency").to_physical().cast(pl.Float64),
        pl.col("n_u").cast(pl.Float64).log1p(), pl.col("in_v").cast(pl.Float64).log1p(),
        pl.col("n_uv").cast(pl.Float64).log1p(), ((pl.col("t") % DAY) / 60.0),
    ).to_numpy()
    burn = (d["t"] < t_end).to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.choice(np.nonzero(burn)[0], size=min(200_000, int(burn.sum())), replace=False)
    m = IsolationForest(n_estimators=200, random_state=seed, n_jobs=-1).fit(feats[idx])
    return -m.score_samples(feats)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="HI-Small")
    ap.add_argument("--regions", default="metis", choices=["metis", "leiden", "hash", "flat"])
    ap.add_argument("--k", type=int, default=64)
    ap.add_argument("--window-hours", type=float, default=48)
    ap.add_argument("--no-baselines", action="store_true")
    args = ap.parse_args()

    p = Periods()
    window = int(args.window_hours * 60)
    df = ibm.load(args.split, ROOT / "data/processed").filter(pl.col("src") != pl.col("dst"))
    n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
    timings: dict[str, float] = {}

    t0 = time.perf_counter()
    region = build_regions(df, n_acc, p, args.regions, args.k)
    timings["regions"] = time.perf_counter() - t0
    fitted = fit_null(df, region, p)
    d = nested_scores(df, region, n_acc, fitted, window=window, timings=timings)
    for name, comps in VARIANTS.items():
        d = add_rolling_combined(d, comps, name, p)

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

    tag = f"{args.split}_{args.regions}{args.k if args.regions in ('metis', 'hash') else ''}_w{int(args.window_hours)}"
    out = ROOT / "results" / "exp_nested" / tag
    out.mkdir(parents=True, exist_ok=True)
    pl.Config.set_tbl_rows(100); pl.Config.set_tbl_cols(20); pl.Config.set_tbl_width_chars(220)
    print(f"[{tag}] alpha={fitted.alpha:.3f} | runtime (s):", {k: round(v, 1) for k, v in timings.items()})
    for period in ("val", "test"):
        res = evaluate(d, cols, period)
        res.write_csv(out / f"metrics_{period}.csv")
        print(f"\nperiod={period}"); print(res.with_columns(pl.col(pl.Float64).round(4)))

    typ = typology_recall(d, [c for c in ("midas_r", "structure_only", "choice_only", "nested") if c in cols], "test", 0.01)
    typ.write_csv(out / "typology_test.csv")
    print("\nattempt detection at 1% budget (test):")
    print(typ.pivot(on="score", index="pattern", values="attempt_det").with_columns(pl.col(pl.Float64).round(3)))

    test = d.filter(period_of(pl.col("t")) == "test")
    fdr_rows = []
    for q in (0.001, 0.01, 0.05, 0.1):
        rej = bh(test["nested_p"].to_numpy(), q)
        y = test["label"].to_numpy()
        fdr_rows.append({"q": q, "alerts": int(rej.sum()), "precision": float(y[rej].mean()) if rej.any() else 0.0,
                         "recall": float(y[rej].sum() / y.sum())})
    fdr = pl.DataFrame(fdr_rows)
    fdr.write_csv(out / "fdr_test.csv")
    print("\nBH alerts on test:"); print(fdr)
    attribution = (test.filter(pl.col("is_new") & (pl.col("label") == 1) & (pl.col("pattern").is_not_null()))
                   .group_by("pattern").agg(pl.col("s_local_novel", "s_regional", "s_global").mean())
                   .sort("pattern"))
    attribution.write_csv(out / "attribution_test.csv")
    print("\nmean choice surprise by scale, laundering transactions to new counterparties (test):")
    print(attribution.with_columns(pl.col(pl.Float64).round(2)))
    (out / "run.json").write_text(json.dumps({"args": vars(args), "timings": timings,
                                              "alpha": fitted.alpha}, indent=2))
    d.filter(period_of(pl.col("t")).is_in(["val", "test"])).select(
        "t", "src", "dst", "label", "pattern", "attempt", *cols, "nested_p", "chain_len", "on_cycle"
    ).write_parquet(out / "scores.parquet")


if __name__ == "__main__":
    main()
