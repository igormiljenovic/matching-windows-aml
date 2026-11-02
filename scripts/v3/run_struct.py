"""Structural component of v3 for one dataset and one null (nna.scoring.structural).

Writes results/v3/struct/<dataset>_<null>.parquet: per account and evaluation day the statistic
p-values, the structural score and its calibrated p_struct. Labels are not read here.

Usage: bash scripts/run.sh scripts/v3/run_struct.py --dataset HI-Large-s1 --null metis [--members 20]
"""
from __future__ import annotations

import argparse
import gc
import json
import resource
import time
from pathlib import Path

import numpy as np
import polars as pl

from nna.data import registry
from nna.eval.protocol import DAY
from nna.models.simulate import simulate_stream
from nna.pipeline import build_regions, fit_null
from nna.scoring import structural as S

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "v3" / "struct"


def rss_gb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 ** 2


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True, choices=list(registry.DATASETS))
    ap.add_argument("--null", required=True, choices=["metis", "flat"])
    ap.add_argument("--members", type=int, default=20)
    ap.add_argument("--out", default=None, help="output directory (default: the frozen results/v3/struct)")
    args = ap.parse_args()
    out_dir = Path(args.out) if args.out else OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    df, _ = registry.load(args.dataset)
    df = (df.filter(pl.col("src") != pl.col("dst"))
          .select("t", "src", "dst", "amount_usd", "fmt"))  # labels are not needed for scoring
    p = registry.periods_for(df)
    n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
    days = list(range(p.burn_in_end, p.test_end))
    real_days = list(range(max(1, p.burn_in_end - S.REF_DAYS), p.test_end))
    burn = df.filter(pl.col("t") < p.burn_in_end * DAY)
    indeg = np.bincount(burn["dst"].to_numpy(), minlength=n_acc)
    indeg_bin = np.minimum(np.floor(np.log2(1 + indeg)).astype(np.int64), 15)
    del burn
    nested = args.null == "metis"
    region = build_regions(df, n_acc, p, args.null, 64)
    fitted = fit_null(df, region, p)

    real = S.strata(S.stream_stats(df, real_days), region, indeg_bin, nested)
    recent_src = S.Hist(); recent_src.add(real)
    recent = recent_src.shifted(days); del recent_src
    real = real.filter(pl.col("day").is_in(days))
    print(f"[{args.dataset}/{args.null}] real account-days {real.height:,}  {time.time() - t0:.0f}s  rss {rss_gb():.1f} GB",
          flush=True)

    ens = S.Hist()
    targets = []
    rng = np.random.default_rng(0)
    for r in range(args.members):
        sim = simulate_stream(df, region, alpha=fitted.alpha, kappa=50.0, beta=0.5,
                              fmt_mu=fitted.fmt_mu, fmt_sigma=fitted.fmt_sigma, seed=1000 + r)
        sim = sim.filter(pl.col("src") != pl.col("dst"))
        st = S.strata(S.stream_stats(sim, days), region, indeg_bin, nested)
        del sim
        ens.add(st)
        if r < 2:
            targets.append(st.filter(pl.Series(rng.random(st.height) < S.TARGET_FRAC)))
        del st
        gc.collect()
        print(f"  member {r}  {time.time() - t0:.0f}s  rss {rss_gb():.1f} GB", flush=True)

    real_sc = S.double_score(real, ens, recent)
    syn_sc = S.double_score(pl.concat(targets), ens, recent)
    out = S.calibrate(real_sc, syn_sc)
    out.write_parquet(out_dir / f"{args.dataset}_{args.null}.parquet")
    info = {"dataset": args.dataset, "null": args.null, "members": args.members, "account_days": out.height,
            "periods": [p.burn_in_end, p.val_end, p.test_end], "runtime_s": time.time() - t0, "peak_rss_gb": rss_gb()}
    (out_dir / f"{args.dataset}_{args.null}.json").write_text(json.dumps(info, indent=2))
    print(info, flush=True)


if __name__ == "__main__":
    main()
