"""FlowScope baseline on IBM AMLworld, run per daily window on the validation and test days."""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import polars as pl

from nna.baselines.flowscope import flowscope
from nna.data import registry
from nna.eval.protocol import DAY, evaluate, evaluate_accounts, typology_recall

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", "--split", dest="dataset", default="HI-Small", choices=list(registry.DATASETS))
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--blocks", type=int, nargs="+", default=[10, 50])
    ap.add_argument("--alpha", type=float, default=4.0)
    args = ap.parse_args()
    registry.guard_labels(args.dataset, args.final)
    df, spec = registry.load(args.dataset)
    df = df.filter(pl.col("src") != pl.col("dst"))
    p = registry.periods_for(df)
    n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
    df = df.filter((pl.col("t") >= p.burn_in_end * DAY) & (pl.col("t") < p.test_end * DAY))
    day = (df["t"] // DAY).to_numpy()
    cols = []
    for b in args.blocks:
        sc = np.zeros(df.height); t0 = time.perf_counter()
        for dd in np.unique(day):
            m = day == dd
            sc[m] = flowscope(df.filter(pl.Series(m)), n_acc, n_blocks=b, alpha=args.alpha)
        name = f"flowscope_b{b}"
        print(f"{name}: {time.perf_counter() - t0:.1f}s")
        df = df.with_columns(pl.Series(name, sc)); cols.append(name)
    out = ROOT / "results" / "exp_flowscope" / args.dataset
    out.mkdir(parents=True, exist_ok=True)
    pl.Config.set_tbl_width_chars(200)
    acc = registry.account_labels(args.dataset) if spec.label_level == "account" else None
    for period in ("val", "test"):
        res = evaluate_accounts(df, cols, acc, period, p) if acc is not None else evaluate(df, cols, period, p=p)
        res.write_csv(out / f"metrics_{period}.csv")
        print(period); print(res.with_columns(pl.col(pl.Float64).round(4)))
    if spec.label_level == "tx" and df["pattern"].drop_nulls().len() > 0:
        typology_recall(df, cols, "test", 0.01, p).write_csv(out / "typology_test.csv")
    df.select("t", "src", "dst", "label", *cols).write_parquet(out / "scores.parquet")


if __name__ == "__main__":
    main()
