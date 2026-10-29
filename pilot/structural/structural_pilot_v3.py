"""Pilot, iteration 3: double calibration of the structural comparison (see structural_pilot_v2.py).

Iteration 2 showed that the structural p-values are miscalibrated: the synthetic graphs are "cleaner"
than real traffic, so many normal accounts look unusual (thousands of false BH alerts) and the
combination with v2 loses the top of the ranking. Iteration 3 applies the repair that fixed the
frozen v2 detector: every structural statistic, and then the structural score itself, is calibrated
both against the synthetic accounts of the same day and stratum (ensemble) and against the observed
accounts of the same stratum on the three preceding days (recent traffic), keeping the larger
p-value. Iteration-2 scores (ensemble only) are reported alongside for the nested null.

Development datasets only; exploratory.
Usage: wsl -d Debian -- bash scripts/run.sh pilot/structural/structural_pilot_v3.py HI-Small [--members 20]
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
from nna.scoring.combine import acat, bh, conformal_p

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "results_v3"
REF_DAYS = 3
STATS = ["fin", "fout", "hub", "sg_src", "sg_dst", "cyc", "sg_src_amt", "sg_dst_amt", "pt"]
HUB = 50
MATCH = np.log(1.1)
PRIMARY = "dbl_fisher_wo_fans"


def window_stats(d: pl.DataFrame, day: int) -> pl.DataFrame:
    """Structural statistics per account for the 48 h window ending with `day`."""
    w = d.filter((pl.col("t") >= (day - 1) * DAY) & (pl.col("t") < (day + 1) * DAY))
    e = w.group_by("src", "dst").agg(pl.col("amount_usd").fill_nan(0).sum().alias("amt"))
    fin = e.group_by("dst").agg(pl.len().alias("fin")).rename({"dst": "a"})
    fout = e.group_by("src").agg(pl.len().alias("fout")).rename({"src": "a"})
    deg = pl.concat([e.select(pl.col("src").alias("a")), e.select(pl.col("dst").alias("a"))]).group_by("a").len()
    small = deg.filter(pl.col("len") <= HUB).select(pl.col("a").alias("x"))
    e1 = e.rename({"src": "a", "dst": "x", "amt": "amt1"}).join(small, on="x")
    e2 = e.rename({"src": "x", "dst": "b", "amt": "amt2"})
    two = (e1.join(e2, on="x").filter(pl.col("a") != pl.col("b"))
           .with_columns(((pl.col("amt1").clip(lower_bound=1e-2).log() - pl.col("amt2").clip(lower_bound=1e-2).log()).abs()
                          <= MATCH).alias("m")))
    sg = two.group_by("a", "b").agg(pl.col("x").n_unique().alias("k"),
                                    pl.col("x").filter(pl.col("m")).n_unique().alias("k_amt"))
    sg_src = sg.filter(pl.col("k") >= 2).group_by("a").agg(pl.len().alias("sg_src"))
    sg_dst = sg.filter(pl.col("k") >= 2).group_by("b").agg(pl.len().alias("sg_dst")).rename({"b": "a"})
    sg_src_amt = sg.filter(pl.col("k_amt") >= 2).group_by("a").agg(pl.len().alias("sg_src_amt"))
    sg_dst_amt = sg.filter(pl.col("k_amt") >= 2).group_by("b").agg(pl.len().alias("sg_dst_amt")).rename({"b": "a"})
    pt = two.filter(pl.col("m")).group_by("x").agg(pl.len().alias("pt")).rename({"x": "a"})
    c2 = (e1.select("a", "x").join(e.select(pl.col("src").alias("x"), pl.col("dst").alias("a2")), on="x")
          .filter(pl.col("a") == pl.col("a2")).select("a", "x"))
    c3 = (two.select("a", "x", "b").join(e.select(pl.col("src").alias("b"), pl.col("dst").alias("a2")), on="b")
          .filter(pl.col("a") == pl.col("a2")).select("a", "x"))
    cyc = pl.concat([c2, c3]).unique().group_by("a").agg(pl.len().alias("cyc"))
    acc = pl.concat([e.select(pl.col("src").alias("a")), e.select(pl.col("dst").alias("a"))]).unique()
    sent = w.group_by("src").agg(pl.len().alias("n_sent")).rename({"src": "a"})
    out = acc
    for t in (fin, fout, sg_src, sg_dst, cyc, sg_src_amt, sg_dst_amt, pt, sent):
        out = out.join(t, on="a", how="left")
    cols = [c for c in STATS if c != "hub"] + ["n_sent"]
    out = out.with_columns([pl.col(c).fill_null(0) for c in cols])
    return out.with_columns(pl.min_horizontal("fin", "fout").alias("hub"), pl.lit(day).alias("day"))


def strata(s: pl.DataFrame, region: np.ndarray, indeg_bin: np.ndarray, nested: bool) -> pl.DataFrame:
    a = s["a"].to_numpy()
    key = (np.floor(np.log2(1 + s["n_sent"].to_numpy())).astype(np.int64) * 16 + indeg_bin[a]) * 1000
    if nested:
        key = key + region[a]
    return s.with_columns(pl.Series("key", key))


def pvalues(real: pl.DataFrame, syn: pl.DataFrame) -> pl.DataFrame:
    """Per statistic: p = (1 + #syn >= x) / (N + 1) within the same (day, key) stratum; Fisher score."""
    real = real.with_row_index("_rid")  # targets may repeat (a, day) when several members are scored
    out = real.select("_rid", "a", "day", "key")
    tot = syn.group_by("day", "key").len().rename({"len": "N"})
    out = out.join(tot, on=["day", "key"], how="left").with_columns(pl.col("N").fill_null(0))
    for c in STATS:
        ge = (syn.group_by("day", "key", c).len()
              .sort("day", "key", c, descending=[False, False, True])
              .with_columns(pl.col("len").cum_sum().over("day", "key").alias("n_ge"))
              .select("day", "key", pl.col(c).alias("v"), "n_ge"))
        r = real.select("_rid", "day", "key", pl.col(c).alias("v")).sort("v")
        m = r.join_asof(ge.sort("v"), on="v", by=["day", "key"], strategy="forward")
        out = out.join(m.select("_rid", pl.col("n_ge").fill_null(0).alias(f"ge_{c}")), on="_rid")
        out = out.with_columns(((1 + pl.col(f"ge_{c}")) / (1 + pl.col("N"))).alias(f"p_{c}")).drop(f"ge_{c}")
    out = out.sort("_rid").drop("_rid")
    return out.with_columns((-pl.sum_horizontal([pl.col(f"p_{c}").log() for c in STATS])).alias("struct"))


def double(pv_ens: pl.DataFrame, pv_rec: pl.DataFrame) -> pl.DataFrame:
    """Per statistic p = max(p_ensemble, p_recent); Fisher score over the statistics."""
    pe = pv_ens.select("a", "day", "key", *[f"p_{c}" for c in STATS])
    pr = pv_rec.select(*[pl.col(f"p_{c}").alias(f"r_{c}") for c in STATS])
    out = pl.concat([pe, pr], how="horizontal").with_columns(
        [pl.max_horizontal(f"p_{c}", f"r_{c}").alias(f"p_{c}") for c in STATS]).drop([f"r_{c}" for c in STATS])
    return out.with_columns((-pl.sum_horizontal([pl.col(f"p_{c}").log() for c in STATS])).alias("struct"))


def recent_ref(real_k: pl.DataFrame, days: list[int]) -> pl.DataFrame:
    """Observed account-days of days d-3..d-1, relabelled as reference rows of day d."""
    ref = pl.concat([real_k.with_columns((pl.col("day") + s).alias("day")) for s in range(1, REF_DAYS + 1)])
    return ref.filter(pl.col("day").is_in(days))


def calibrate_double(real_pv: pl.DataFrame, syn_pv: pl.DataFrame) -> pl.DataFrame:
    """p_struct = max(score vs synthetic account-days of the day, score vs observed account-days of the
    preceding days); the recent part is skipped when fewer than 100 earlier rows exist."""
    parts = []
    for r in real_pv.partition_by("day"):
        dd = r["day"][0]
        x = r["struct"].to_numpy()
        p_e = conformal_p(syn_pv.filter(pl.col("day") == dd)["struct"].to_numpy(), x)
        prev = real_pv.filter((pl.col("day") >= dd - REF_DAYS) & (pl.col("day") < dd))["struct"].to_numpy()
        p_r = conformal_p(prev, x) if len(prev) >= 100 else np.zeros_like(x)
        parts.append(r.with_columns(pl.Series("p_struct", np.maximum(p_e, p_r))))
    return pl.concat(parts)


def calibrate(real_pv: pl.DataFrame, syn_pv: pl.DataFrame) -> pl.DataFrame:
    """p_struct of each real account-day: its structural score against synthetic account-days of that day."""
    parts = []
    for r in real_pv.partition_by("day"):
        dd = r["day"][0]
        cal = syn_pv.filter(pl.col("day") == dd)["struct"].to_numpy()
        parts.append(r.with_columns(pl.Series("p_struct", conformal_p(cal, r["struct"].to_numpy()))))
    return pl.concat(parts)


def metrics(y: np.ndarray, s: np.ndarray) -> dict:
    s = np.nan_to_num(s.astype(np.float64), nan=0.0, posinf=1e300)
    return {"auprc": float(average_precision_score(y, s)), "r@1%": recall_at_budget(y, s, 0.01)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", choices=["HI-Small", "LI-Small", "TransXion"])
    ap.add_argument("--members", type=int, default=20)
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
    all_days = list(range(max(1, p.burn_in_end - REF_DAYS), p.test_end))  # recent reference needs 3 earlier days
    real_stats = pl.concat([window_stats(df, d) for d in all_days])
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
            syn.append(strata(pl.concat([window_stats(sim, d) for d in days]), region, indeg_bin, null == "metis"))
            print(f"  {null} member {r} {time.time() - t0:.0f}s", flush=True)
        pool = pl.concat(syn)
        nested = null == "metis"
        real_k = strata(real_stats, region, indeg_bin, nested)
        ref = recent_ref(real_k, days)
        real_eval = real_k.filter(pl.col("day").is_in(days))
        targets = pl.concat(syn[:2])  # calibration targets: two members (self-inclusion is negligible)
        pv_ens = pvalues(real_eval, pool)
        syn_ens = pvalues(targets, pool)
        scores[null] = calibrate_double(double(pv_ens, pvalues(real_eval, ref)), double(syn_ens, pvalues(targets, ref)))
        scores[null].write_parquet(OUT / f"{args.dataset}_{null}_account_day.parquet")
        if nested:  # iteration-2 scores for comparison
            scores["metis_ens"] = calibrate(pv_ens, syn_ens)
        del syn, pool

    tx = df.with_row_index("rid").with_columns((pl.col("t") // DAY).alias("day"), period_of(pl.col("t"), p).alias("period"))
    tx = tx.filter(pl.col("period").is_in(["val", "test"]))
    for null, pv in scores.items():
        s = pv.select("a", "day", "struct", "p_struct")
        tx = (tx.join(s.rename({"a": "src", "struct": "s1", "p_struct": "p1"}), on=["src", "day"], how="left")
                .join(s.rename({"a": "dst", "struct": "s2", "p_struct": "p2"}), on=["dst", "day"], how="left")
                .with_columns(pl.max_horizontal(pl.col("s1").fill_null(0), pl.col("s2").fill_null(0)).alias(f"struct_{null}"),
                              pl.min_horizontal(1.0, 2 * pl.min_horizontal(pl.col("p1").fill_null(1.0), pl.col("p2").fill_null(1.0)))
                              .alias(f"p_struct_{null}"))
                .drop("s1", "s2", "p1", "p2"))
    tx = tx.sort("rid")

    res = {"dataset": args.dataset, "members": args.members, "periods": [p.burn_in_end, p.val_end, p.test_end]}
    for period in ("val", "test"):
        d = tx.filter(pl.col("period") == period)
        y = d["label"].to_numpy()
        res[period] = {f"struct_{n}": metrics(y, d[f"struct_{n}"].to_numpy()) for n in scores}

    ens = pl.read_parquet(ROOT / f"results/exp_ensemble/{args.dataset}_metis64_R20/scores_test.parquet",
                          columns=["t", "src", "dst", PRIMARY, f"{PRIMARY}_p"])
    test = tx.filter(pl.col("period") == "test")
    if len(ens) != len(test) or not ((ens["t"] == test["t"]) & (ens["src"] == test["src"])).all():
        raise ValueError("v2 scores do not align with the test rows")
    y = test["label"].to_numpy()
    pv2 = np.clip(np.nan_to_num(ens[f"{PRIMARY}_p"].to_numpy(), nan=1.0), 1e-300, 1.0)
    comb = {"v2": ens[PRIMARY].to_numpy()}
    pvals = {"v2": pv2}
    for n in scores:
        ps = np.clip(test[f"p_struct_{n}"].to_numpy(), 1e-300, 1.0)
        P = np.column_stack([pv2, ps])
        t_ac = acat(P)
        pvals[f"acat_{n}"] = np.clip(0.5 - np.arctan(t_ac) / np.pi, 1e-300, 1.0)
        comb[f"struct_{n}"] = -np.log(ps)
        comb[f"acat_{n}"] = t_ac
        comb[f"minp_{n}"] = -np.log(np.minimum(1.0, 2 * np.minimum(pv2, ps)))
        comb[f"fisher_{n}"] = -np.log(pv2) - np.log(ps)
    res["test_tx"] = {k: metrics(y, v) for k, v in comb.items()}
    res["bh_q0.1"] = {k: {"alerts": int(r.sum()), "true": int(y[r].sum())}
                      for k, v in pvals.items() for r in [bh(v, 0.1)]}

    # account level: positive if the account takes part in a laundering transaction of the test period
    cols = list(comb)
    t2 = test.select("src", "dst", "label").with_columns(*[pl.Series(k, np.nan_to_num(v, posinf=1e300)) for k, v in comb.items()])
    acc = pl.concat([t2.select(pl.col("src").alias("id"), "label", *cols), t2.select(pl.col("dst").alias("id"), "label", *cols)])
    acc = acc.group_by("id").agg(pl.col("label").max(), *[pl.col(c).max() for c in cols])
    ya = acc["label"].to_numpy()
    res["test_account"] = {c: metrics(ya, acc[c].to_numpy()) for c in cols}
    res["test_account"]["_positives"] = int(ya.sum()); res["test_account"]["_accounts"] = int(len(ya))

    test = test.with_columns(*[pl.Series(k, np.nan_to_num(v, posinf=1e300)) for k, v in comb.items()])
    typ = typology_recall(test.drop("period", "rid"), ["v2", "struct_metis", "struct_flat", "fisher_metis", "fisher_flat",
                                                       "acat_metis", "fisher_metis_ens"], "test", 0.01, p)
    typ.write_csv(OUT / f"{args.dataset}_typology_test.csv")
    res["typology_test"] = typ.to_dicts()
    res["runtime_s"] = time.time() - t0
    (OUT / f"{args.dataset}.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "typology_test"}, indent=1))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    main()
