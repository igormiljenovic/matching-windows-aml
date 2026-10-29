"""Pilot: structural comparison of the observed graph with graphs sampled from the nested null.

Idea (author): the global / regional / local null model generates random transaction graphs with the
observed specification; laid over the observed graph, whatever deviates from them is an outlier.
The frozen detector uses the null mostly per transaction (counterparty surprise). This pilot instead
compares *local structures* around every account with the same structures in the synthetic graphs.

For every account a and day d (window: days d-1 and d, i.e. 48 h ending with day d) on distinct
directed pairs of the window:
  fin      distinct senders to a                                     (fan-in)
  fout     distinct receivers of a                                   (fan-out)
  hub      min(fin, fout)                                            (gather-scatter hub)
  sg_src   distinct b reached as a -> x -> b through >= 2 distinct x (scatter-gather, a = source)
  sg_dst   distinct s with s -> x -> a through >= 2 distinct x       (scatter-gather, a = sink)
  cyc      distinct x on a 2- or 3-cycle a -> x (-> y) -> a          (cycles)
Intermediaries x with more than HUB distinct counterparties in the window are skipped (merchants,
exchanges), in the observed and the synthetic graphs alike.

Reference: the same statistics of accounts in R synthetic streams on the same day, pooled within a
stratum. Strata are (region, sending-activity bin in the window, burn-in in-degree bin) for the
nested null and (sending-activity bin, burn-in in-degree bin) for the flat null; sending activity is
identical in observed and synthetic streams, because the simulator keeps who sends when. Per
statistic, p = (1 + #synthetic >= x) / (N + 1); the account-day score is Fisher's -sum log p, and a
transaction gets the larger score of its sender and receiver on its day.

Development datasets only (their labels may be inspected); held-out data stay untouched.
Exploratory: the window includes later transactions of the same day (not causal).

Usage: wsl -d Debian -- bash scripts/run.sh pilot/structural/structural_pilot.py HI-Small [--members 10]
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from nna.data import registry
from nna.eval.protocol import DAY, period_of, recall_at_budget, typology_recall
from nna.models.simulate import simulate_stream
from nna.pipeline import build_regions, fit_null

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "results"
STATS = ["fin", "fout", "hub", "sg_src", "sg_dst", "cyc"]
HUB = 50
PRIMARY = "dbl_fisher_wo_fans"


def window_stats(d: pl.DataFrame, day: int) -> pl.DataFrame:
    """Structural statistics per account for the 48 h window ending with `day`."""
    w = d.filter((pl.col("t") >= (day - 1) * DAY) & (pl.col("t") < (day + 1) * DAY))
    e = w.select("src", "dst").unique()
    fin = e.group_by("dst").agg(pl.len().alias("fin")).rename({"dst": "a"})
    fout = e.group_by("src").agg(pl.len().alias("fout")).rename({"src": "a"})
    deg = pl.concat([e.select(pl.col("src").alias("a")), e.select(pl.col("dst").alias("a"))]).group_by("a").len()
    small = deg.filter(pl.col("len") <= HUB).select(pl.col("a").alias("x"))
    e1 = e.rename({"src": "a", "dst": "x"}).join(small, on="x")          # a -> x, x small
    e2 = e.rename({"src": "x", "dst": "b"})                               # x -> b
    two = e1.join(e2, on="x").filter(pl.col("a") != pl.col("b"))        # a -> x -> b
    sg = two.group_by("a", "b").agg(pl.col("x").n_unique().alias("k")).filter(pl.col("k") >= 2)
    sg_src = sg.group_by("a").agg(pl.len().alias("sg_src"))
    sg_dst = sg.group_by("b").agg(pl.len().alias("sg_dst")).rename({"b": "a"})
    back = e.rename({"src": "b", "dst": "a2"})
    c2 = e1.join(e.rename({"src": "x", "dst": "a2"}), on="x").filter(pl.col("a") == pl.col("a2")).select("a", "x")
    c3 = (two.join(back, on="b").filter(pl.col("a") == pl.col("a2")).select("a", "x"))
    cyc = pl.concat([c2, c3]).unique().group_by("a").agg(pl.len().alias("cyc"))
    acc = pl.concat([e.select(pl.col("src").alias("a")), e.select(pl.col("dst").alias("a"))]).unique()
    sent = w.group_by("src").agg(pl.len().alias("n_sent")).rename({"src": "a"})
    out = acc
    for t in (fin, fout, sg_src, sg_dst, cyc, sent):
        out = out.join(t, on="a", how="left")
    out = out.with_columns([pl.col(c).fill_null(0) for c in ("fin", "fout", "sg_src", "sg_dst", "cyc", "n_sent")])
    return out.with_columns(pl.min_horizontal("fin", "fout").alias("hub"), pl.lit(day).alias("day"))


def strata(s: pl.DataFrame, region: np.ndarray, indeg_bin: np.ndarray, nested: bool) -> pl.DataFrame:
    a = s["a"].to_numpy()
    key = (np.floor(np.log2(1 + s["n_sent"].to_numpy())).astype(np.int64) * 16 + indeg_bin[a]) * 1000
    if nested:
        key = key + region[a]
    return s.with_columns(pl.Series("key", key))


def pvalues(real: pl.DataFrame, syn: pl.DataFrame) -> pl.DataFrame:
    """Per statistic: p = (1 + #syn >= x) / (N + 1) within the same (day, key) stratum."""
    out = real.select("a", "day", "key")
    tot = syn.group_by("day", "key").len().rename({"len": "N"})
    out = out.join(tot, on=["day", "key"], how="left").with_columns(pl.col("N").fill_null(0))
    for c in STATS:
        ge = (syn.group_by("day", "key", c).len()
              .sort("day", "key", c, descending=[False, False, True])
              .with_columns(pl.col("len").cum_sum().over("day", "key").alias("n_ge"))
              .select("day", "key", pl.col(c).alias("v"), "n_ge"))
        r = real.select("a", "day", "key", pl.col(c).alias("v")).sort("v")
        m = r.join_asof(ge.sort("v"), on="v", by=["day", "key"], strategy="forward")
        out = out.join(m.select("a", "day", pl.col("n_ge").fill_null(0).alias(f"ge_{c}")), on=["a", "day"])
        out = out.with_columns(((1 + pl.col(f"ge_{c}")) / (1 + pl.col("N"))).alias(f"p_{c}")).drop(f"ge_{c}")
    return out.with_columns((-pl.sum_horizontal([pl.col(f"p_{c}").log() for c in STATS])).alias("struct"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", choices=["HI-Small", "LI-Small", "TransXion"])
    ap.add_argument("--members", type=int, default=10)
    args = ap.parse_args()
    if registry.DATASETS[args.dataset].heldout:
        raise PermissionError("pilot runs on development datasets only")
    t0 = time.time()
    df, _ = registry.load(args.dataset)
    df = df.filter(pl.col("src") != pl.col("dst"))
    p = registry.periods_for(df)
    n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
    days = list(range(p.burn_in_end, p.test_end))
    burn = df.filter(pl.col("t") < p.burn_in_end * DAY)
    indeg = np.bincount(burn["dst"].to_numpy(), minlength=n_acc)
    indeg_bin = np.minimum(np.floor(np.log2(1 + indeg)).astype(np.int64), 15)
    real_stats = pl.concat([window_stats(df, d) for d in days])
    print(f"[{args.dataset}] real stats {real_stats.shape} {time.time() - t0:.0f}s", flush=True)

    scores = {}
    for null in ("metis", "flat"):
        region = build_regions(df, n_acc, p, null, 64)
        fitted = fit_null(df, region, p)
        syn = []
        for r in range(args.members):
            sim = simulate_stream(df, region, alpha=fitted.alpha, kappa=50.0, beta=0.5,
                                  fmt_mu=fitted.fmt_mu, fmt_sigma=fitted.fmt_sigma, seed=1000 + r)
            sim = sim.filter(pl.col("src") != pl.col("dst"))
            syn.append(pl.concat([window_stats(sim, d) for d in days]))
            print(f"  {null} member {r} {time.time() - t0:.0f}s", flush=True)
        nested = null == "metis"
        syn_all = strata(pl.concat(syn), region, indeg_bin, nested)
        pv = pvalues(strata(real_stats, region, indeg_bin, nested), syn_all)
        scores[null] = pv
        pv.write_parquet(OUT / f"{args.dataset}_{null}_account_day.parquet")

    # transaction scores: max of sender and receiver account-day score
    tx = df.with_row_index("rid").with_columns((pl.col("t") // DAY).alias("day"), period_of(pl.col("t"), p).alias("period"))
    tx = tx.filter(pl.col("period").is_in(["val", "test"]))
    for null, pv in scores.items():
        s = pv.select("a", "day", "struct")
        tx = (tx.join(s.rename({"a": "src", "struct": "s_src"}), on=["src", "day"], how="left")
                .join(s.rename({"a": "dst", "struct": "s_dst"}), on=["dst", "day"], how="left")
                .with_columns(pl.max_horizontal(pl.col("s_src").fill_null(0), pl.col("s_dst").fill_null(0)).alias(f"struct_{null}"))
                .drop("s_src", "s_dst"))

    res = {"dataset": args.dataset, "members": args.members, "periods": [p.burn_in_end, p.val_end, p.test_end]}
    for period in ("val", "test"):
        d = tx.filter(pl.col("period") == period)
        y = d["label"].to_numpy()
        res[period] = {k: {"auprc": float(average_precision_score(y, d[k].to_numpy())),
                           "r@1%": recall_at_budget(y, d[k].to_numpy(), 0.01)} for k in ("struct_metis", "struct_flat")}
    # complementarity with the frozen v2 detector on the test period (rank-based Fisher of both scores)
    ens = pl.read_parquet(ROOT / f"results/exp_ensemble/{args.dataset}_metis64_R20/scores_test.parquet",
                          columns=["t", "src", "dst", PRIMARY])
    test = tx.filter(pl.col("period") == "test")
    # scores_test.parquet holds the test rows of the same self-loop-free stream in stream order
    test = test.sort("rid")
    if len(ens) != len(test) or not ((ens["t"] == test["t"]) & (ens["src"] == test["src"])).all():
        raise ValueError("v2 scores do not align with the test rows")
    test = test.with_columns(ens[PRIMARY].alias("v2"))
    res["v2_matched"] = float(test["v2"].is_not_null().mean())
    y = test["label"].to_numpy()
    n = len(test)

    def rank_p(x):
        r = np.argsort(np.argsort(-np.nan_to_num(x, nan=-1e300), kind="stable"), kind="stable")
        return (r + 1) / (n + 1)

    v2 = test["v2"].to_numpy()
    comb = {"v2": v2}
    for null in ("metis", "flat"):
        comb[f"v2+struct_{null}"] = -np.log(rank_p(v2)) - np.log(rank_p(test[f"struct_{null}"].to_numpy()))
    res["test_combined"] = {k: {"auprc": float(average_precision_score(y, np.nan_to_num(v))),
                                "r@1%": recall_at_budget(y, np.nan_to_num(v), 0.01)} for k, v in comb.items()}
    test = test.with_columns(*[pl.Series(k, np.nan_to_num(v)) for k, v in comb.items() if k != "v2"],
                             pl.col("v2").fill_null(0))
    typ = typology_recall(test.drop("period", "rid"), ["v2", "struct_metis", "struct_flat", "v2+struct_metis"], "test", 0.01, p)
    typ.write_csv(OUT / f"{args.dataset}_typology_test.csv")
    res["typology_test"] = typ.to_dicts()
    res["runtime_s"] = time.time() - t0
    (OUT / f"{args.dataset}.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "typology_test"}, indent=1))
    print(typ.sort("pattern", "score"))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    main()
