"""E1 audit (docs/PLAN_v4.md): AMLGentex in generator order against random order within a daily step.

Rules fixed before the first run:
  MIDAS-R AUPRC falls by at least 50% with the random order -> its win on AMLGentex comes largely from the adapter;
  recall of v2 stays below chance with the random order -> the generator, not the order, is the cause.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e1_audit.py [NAME]   (default e1-10k-s0)
Output: results/v4/e1/<NAME>.json and text on stdout.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

from nna.data import registry
from nna.data.adapters import RAW
from nna.eval.protocol import DAY, period_of

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
TYPES = {1: "FAN-OUT", 2: "FAN-IN", 3: "CYCLE", 4: "BIPARTITE", 5: "STACK", 6: "RANDOM", 7: "SCATTER-GATHER", 8: "GATHER-SCATTER",
         10: "n:single", 11: "n:fan_out", 12: "n:fan_in", 13: "n:forward", 14: "n:mutual", 15: "n:periodical"}


def metric_table(dataset: str) -> dict:
    out = {}
    nested = R / f"exp_nested/{dataset}_metis64_w48/metrics_test.csv"
    ens = R / f"exp_ensemble/{dataset}_metis64_R20/metrics_test.csv"
    for f, names in ((nested, ["midas_r", "iforest", "cons", "chain", "s_choice", "s_local_novel", "fan_out", "fan_in"]), (ens, [PRIMARY, "ens_chain", "ens_choice_only"])):
        m = pl.read_csv(f)
        for n in names:
            x = m.filter(pl.col("score") == n)
            if x.height:
                out[n] = {k: float(x[k][0]) for k in ("auprc", "auroc", "p@100", "p@1000", "r@1%")}
                out["_pos"], out["_n"] = int(x["pos"][0]), int(x["n"][0])
    return out


def time_of_day(df: pl.DataFrame) -> dict:
    x = df.with_columns(((pl.col("t") % DAY) / 60).alias("hour"))
    return {"hour_median_pos": float(x.filter(pl.col("label") == 1)["hour"].median()), "hour_median_neg": float(x.filter(pl.col("label") == 0)["hour"].median()),
            "pos_in_last_hour": float((x.filter(pl.col("label") == 1)["hour"] >= 23).mean()), "neg_in_last_hour": float((x.filter(pl.col("label") == 0)["hour"] >= 23).mean())}


def attempts(df: pl.DataFrame) -> dict:
    a = df.filter(pl.col("attempt") >= 0).group_by("attempt").agg(pl.len().alias("n"), ((pl.col("t") // DAY).n_unique()).alias("days"),
                                                                 ((pl.col("t").max() - pl.col("t").min()) / DAY).alias("span"), pl.col("pattern").first().cast(pl.String))
    peak = (df.filter(pl.col("attempt") >= 0).with_columns((pl.col("t") // DAY).alias("d")).group_by("attempt", "d").len()
            .group_by("attempt").agg(pl.col("len").max().alias("peak")).join(a, on="attempt"))
    return {"attempts": a.height, "tx_median": float(a["n"].median()), "tx_mean": float(a["n"].mean()), "span_days_median": float(a["span"].median()), "active_days_median": float(a["days"].median()),
            "share_of_tx_on_busiest_day": float((peak["peak"] / peak["n"]).mean()),
            "by_type": {t: {"attempts": g.height, "tx_mean": float(g["n"].mean()), "span_median": float(g["span"].median())} for (t,), g in a.group_by("pattern")}}


def amount_match(df: pl.DataFrame, within: float = 0.1) -> dict:
    """Share of rows whose amount lies within 10% of an inflow of the sender in the previous 48 h (the signal of cons)."""
    x = df.select("t", "src", "dst", "amount_usd", "label").with_row_index("rid")
    inflow = x.select(pl.col("dst").alias("a"), pl.col("t").alias("ti"), pl.col("amount_usd").alias("ai")).sort("a", "ti")
    out = x.rename({"src": "a"}).select("rid", "a", "t", "amount_usd", "label")
    j = out.join(inflow, on="a").filter((pl.col("ti") < pl.col("t")) & (pl.col("ti") >= pl.col("t") - 2880))
    j = j.with_columns(((pl.col("amount_usd").log() - pl.col("ai").log()).abs()).alias("d")).group_by("rid", "label").agg(pl.col("d").min())
    tot = out.group_by("label").len().rename({"len": "n"})
    has = j.group_by("label").agg(pl.len().alias("with_inflow"), (pl.col("d") <= np.log(1 + within)).sum().alias("close"))
    t = tot.join(has, on="label", how="left").with_columns(pl.col("with_inflow").fill_null(0), pl.col("close").fill_null(0))
    return {("pos" if r["label"] == 1 else "neg"): {"share_with_inflow": r["with_inflow"] / r["n"], "share_close": r["close"] / r["n"]} for r in t.to_dicts()}


def amount_stats(df: pl.DataFrame) -> dict:
    return {("pos" if k[0] == 1 else "neg"): {"median": float(g["amount_usd"].median()), "p10": float(g["amount_usd"].quantile(0.1)), "p90": float(g["amount_usd"].quantile(0.9))} for k, g in df.group_by("label")}


def top_composition(name: str, dataset: str, k_share: float = 0.01) -> dict:
    """Which generator models fill the top 1% of v2 on the test period."""
    raw = pl.read_parquet(RAW / "amlgentex" / name / "tx_log.parquet")
    acc = pl.read_parquet(registry.PROCESSED / f"{registry.DATASETS[dataset].file}_accounts.parquet")
    r = raw.filter((pl.col("type") != "INITALBALANCE") & (pl.col("nameOrig") >= 0) & (pl.col("nameDest") >= 0) & (pl.col("bankOrig") != "source") & (pl.col("bankDest") != "sink"))
    r = (r.with_columns(pl.col("nameOrig").cast(pl.Utf8).alias("skey"), pl.col("nameDest").cast(pl.Utf8).alias("dkey"), (pl.col("step").cast(pl.Int64)).alias("day"))
         .join(acc.rename({"key": "skey", "id": "src"}), on="skey").join(acc.rename({"key": "dkey", "id": "dst"}), on="dkey")
         .with_columns(pl.col("modelType").cast(pl.Int64))
         .select("day", "src", "dst", "modelType").group_by("day", "src", "dst").agg(pl.col("modelType").first()))
    e = pl.read_parquet(R / f"exp_ensemble/{dataset}_metis64_R20/scores_test.parquet", columns=["t", "src", "dst", "label", PRIMARY])
    t0 = int(raw.filter(pl.col("type") != "INITALBALANCE")["step"].min())
    e = e.with_columns(((pl.col("t") // DAY) + t0).cast(pl.Int64).alias("day"), pl.col(PRIMARY).fill_null(0).fill_nan(0).alias("s"))
    e = e.join(r, on=["day", "src", "dst"], how="left")
    k = max(1, int(round(k_share * e.height)))
    top = e.sort("s", descending=True, maintain_order=True).head(k)
    share_top = top.group_by("modelType").len().with_columns((pl.col("len") / k).alias("share")).select("modelType", "share")
    share_all = e.group_by("modelType").len().with_columns((pl.col("len") / e.height).alias("all")).select("modelType", "all")
    x = share_all.join(share_top, on="modelType", how="left").with_columns(pl.col("share").fill_null(0)).sort("all", descending=True)
    return {"k": k, "models": {TYPES.get(int(m) if m is not None else -1, str(m)): {"share_of_all": a, "share_of_top": s} for m, a, s in x.iter_rows()}}


def main(name: str) -> None:
    res = {}
    for dataset in (f"AMLGentex-{name}", f"AMLGentex-{name}-shuf"):
        df, _ = registry.load(dataset)
        df = df.filter(pl.col("src") != pl.col("dst"))
        p = registry.periods_for(df)
        res[dataset] = {"periods": [p.burn_in_end, p.val_end, p.test_end], "rows": df.height, "positives": int(df["label"].sum()), "metrics": metric_table(dataset), "time": time_of_day(df),
                        "attempts": attempts(df), "amount": amount_stats(df), "match": amount_match(df), "top": top_composition(name, dataset)}
    a, b = res[f"AMLGentex-{name}"], res[f"AMLGentex-{name}-shuf"]
    drop = 1 - b["metrics"]["midas_r"]["auprc"] / a["metrics"]["midas_r"]["auprc"]
    res["reading"] = {"midas_drop_with_random_order": drop, "midas_win_is_adapter_artifact": bool(drop >= 0.5), "v2_recall_generator": a["metrics"][PRIMARY]["r@1%"], "v2_recall_random": b["metrics"][PRIMARY]["r@1%"],
                      "v2_below_chance_with_random_order": bool(b["metrics"][PRIMARY]["r@1%"] < 0.01)}
    out = R / "v4" / "e1"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps(res, indent=1))
    for d in (f"AMLGentex-{name}", f"AMLGentex-{name}-shuf"):
        r = res[d]
        print("==", d, "rows", r["rows"], "pos", r["positives"], "periods", r["periods"], "test n", r["metrics"]["_n"], "test pos", r["metrics"]["_pos"])
        print("%-16s %8s %7s %6s %6s %6s" % ("score", "auprc", "auroc", "p@100", "p@1k", "r@1%"))
        for k, v in r["metrics"].items():
            if not k.startswith("_"):
                print("%-16s %8.4f %7.3f %6.2f %6.3f %6.3f" % (k, v["auprc"], v["auroc"], v["p@100"], v["p@1000"], v["r@1%"]))
        print("time", {k: round(v, 3) for k, v in r["time"].items()})
        print("attempts", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r["attempts"].items() if k != "by_type"})
        print("  ", {t: (x["attempts"], round(x["tx_mean"], 1), round(x["span_median"], 1)) for t, x in r["attempts"]["by_type"].items()})
        print("amount", r["amount"]); print("match within 10% of an inflow in 48 h", r["match"])
        print("top 1% of v2 by generator model (share of top / share of all):", {m: (round(x["share_of_top"], 3), round(x["share_of_all"], 3)) for m, x in r["top"]["models"].items()})
    print("reading", res["reading"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "e1-10k-s0")
