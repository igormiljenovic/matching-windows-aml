"""EXPLORATORY, after the v3 freeze; changes no method and no frozen result (labels of all datasets already seen).
Why is v2 about six times weaker on the IBM Large segments than on the Medium splits of the same size?
Compares the data (attempts, amounts, channels, novelty) and the calibration of the p-values on the test period.
Usage (from the repository root): bash scripts/run.sh scripts/v3/exploratory/diag_large.py [DATASET ...]
Output: results/v3/exploratory/diag_large.json and a table on stdout."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from nna.data import registry
from nna.data.registry import DAY
from nna.eval.protocol import period_of

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
DEFAULT = ["HI-Medium", "LI-Medium"] + [f"HI-Large-s{k}" for k in range(1, 7)] + [f"LI-Large-s{k}" for k in range(1, 7)]
THRESHOLDS = (1e-2, 1e-3, 1e-4, 1e-6)


def struct_p(test: pl.DataFrame, name: str) -> np.ndarray | None:
    f = R / f"v3/struct/{name}_metis.parquet"
    if not f.exists():
        return None
    s = pl.read_parquet(f, columns=["a", "day", "p_struct"])
    t = (test.select("rid", "src", "dst", "day")
         .join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    return np.clip(np.minimum(1.0, 2 * np.minimum(t["p1"].fill_null(1.0).to_numpy(), t["p2"].fill_null(1.0).to_numpy())), 1e-300, 1.0)


def diagnose(name: str) -> dict:
    df, _ = registry.load(name)
    df = df.filter(pl.col("src") != pl.col("dst"))
    p = registry.periods_for(df)
    df = df.with_row_index("rid").with_columns(period_of(pl.col("t"), p).alias("period"), (pl.col("t") // DAY).cast(pl.Int32).alias("day"),
                                               pl.col("fmt").cast(pl.String).alias("channel"))
    past = df.filter(pl.col("t") < p.val_end * DAY)
    test = df.filter(pl.col("period") == "test")
    y = test["label"].to_numpy()
    out = {"dataset": name, "periods": [p.burn_in_end, p.val_end, p.test_end], "n": test.height, "pos": int(y.sum()), "rate": float(y.mean())}

    # laundering attempts on the test period
    pos = test.filter(pl.col("label") == 1)
    out["pos_in_attempt"] = float((pos["attempt"] >= 0).mean())
    att = (pos.filter(pl.col("attempt") >= 0).group_by("attempt")
           .agg(pl.len().alias("n"), (pl.col("t").max() - pl.col("t").min()).alias("span")))
    out["attempts"] = att.height
    out["tx_per_attempt_median"] = float(att["n"].median()); out["tx_per_attempt_mean"] = float(att["n"].mean())
    out["attempt_span_h_median"] = float(att["span"].median()) / 60

    # how the laundering differs from the rest
    neg = test.filter(pl.col("label") == 0)
    out["amount_median_pos"] = float(pos["amount_usd"].median()); out["amount_median_neg"] = float(neg["amount_usd"].median())
    out["ach_share_pos"] = float((pos["channel"] == "ACH").mean()); out["ach_share_neg"] = float((neg["channel"] == "ACH").mean())
    out["auprc_amount"] = float(average_precision_score(y, np.nan_to_num(test["amount_usd"].to_numpy())))
    is_ach = (test["channel"] == "ACH").to_numpy()
    out["auprc_ach_flag"] = float(average_precision_score(y, is_ach.astype(np.float64)))

    # novelty: was the edge or the sender seen before the test period?
    edges = past.select("src", "dst").unique().with_columns(pl.lit(True).alias("seen_edge"))
    srcs = past.select("src").unique().with_columns(pl.lit(True).alias("seen_src"))
    nov = test.select("label", "src", "dst").join(edges, on=["src", "dst"], how="left").join(srcs, on="src", how="left")
    for lab, tag in ((1, "pos"), (0, "neg")):
        x = nov.filter(pl.col("label") == lab)
        out[f"new_edge_{tag}"] = float(x["seen_edge"].is_null().mean()); out[f"new_src_{tag}"] = float(x["seen_src"].is_null().mean())

    # the v2 score: where in the list is it strong, and is it stable over the test days?
    e = pl.read_parquet(R / f"exp_ensemble/{name}_metis64_R20/scores_test.parquet", columns=["t", "src", PRIMARY, f"{PRIMARY}_p"])
    if len(e) != test.height or not ((e["t"] == test["t"]) & (e["src"] == test["src"])).all():
        raise ValueError(f"{name}: scores do not align with the test rows")
    s = np.nan_to_num(e[PRIMARY].to_numpy(), nan=0.0, posinf=1e300)
    pv = np.clip(np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy(), nan=1.0), 1e-300, 1.0)
    out["auprc_v2"] = float(average_precision_score(y, s))
    order = np.argsort(-s, kind="stable")
    for k in (100, 1000, 10000, 100000):
        out[f"precision_top{k}"] = float(y[order[:k]].mean()); out[f"recall_top{k}"] = float(y[order[:k]].sum() / y.sum())
    days = test["day"].to_numpy()
    out["auprc_v2_by_day"] = {int(d): float(average_precision_score(y[days == d], s[days == d])) for d in np.unique(days) if y[days == d].sum() > 0}

    # calibration on the test period, by the share of unlabelled rows below a threshold (it should equal the threshold)
    neg_mask = y == 0
    out["v2_p_share"] = {f"{t:g}": float((pv[neg_mask] < t).mean()) for t in THRESHOLDS}
    ps = struct_p(test, name)
    if ps is not None:
        out["struct_p_share"] = {f"{t:g}": float((ps[neg_mask] < t).mean()) for t in THRESHOLDS}
    return out


def main() -> None:
    rows = [diagnose(n) for n in (sys.argv[1:] or DEFAULT)]
    out = R / "v3" / "exploratory"
    out.mkdir(parents=True, exist_ok=True)
    (out / "diag_large.json").write_text(json.dumps(rows, indent=1))
    cols = ["dataset", "n", "pos", "attempts", "pos_in_attempt", "tx_per_attempt_median", "attempt_span_h_median", "amount_median_pos", "amount_median_neg",
            "ach_share_pos", "ach_share_neg", "new_edge_pos", "new_edge_neg", "auprc_v2", "auprc_amount", "auprc_ach_flag",
            "precision_top1000", "precision_top10000", "recall_top100000"]
    print(pl.DataFrame([{c: r[c] for c in cols} for r in rows]).write_csv(float_precision=4))
    for key in ("v2_p_share", "struct_p_share"):
        print(key, "(thresholds", THRESHOLDS, ")")
        for r in rows:
            if key in r:
                print(" ", r["dataset"], " ".join(f"{v:.2e}" for v in r[key].values()))
    print("auprc_v2_by_day")
    for r in rows:
        print(" ", r["dataset"], " ".join(f"{d}:{v:.3f}" for d, v in r["auprc_v2_by_day"].items()))


if __name__ == "__main__":
    main()
