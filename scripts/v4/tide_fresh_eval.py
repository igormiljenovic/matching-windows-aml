"""The evaluation of docs/PREREGISTRATION_TIDE.md. Reads the sealed labels, so it runs once, after all runs have finished.

Usage (from the repository root): bash scripts/run.sh scripts/v4/tide_fresh_eval.py        the evaluation
                                  bash scripts/run.sh scripts/v4/tide_fresh_eval.py --dry  the same code on the seen Tide data, no fresh label is read
Output: results/v4/tide_fresh/report.json (or report_dry.json) and tables on stdout.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

R = Path("results")
D = Path("data/processed")
PRIMARY = "dbl_fisher_wo_fans"
_spec = importlib.util.spec_from_file_location("e10_fusion", Path(__file__).with_name("e10_fusion.py"))
e10 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e10)
PAIRS = {"HI": ("Tide-HI-s201", "Tide-HI-slow-s201"), "LI": ("Tide-LI-s201", "Tide-LI-slow-s201")}
WINDOWS = [96, 288]
REPLICATES = 200
COLS = ["t", "src", "chain", "s_choice", "fan_in", "fan_out", "s_local_novel", "midas_r"]


def clean(x) -> np.ndarray:
    return np.nan_to_num(x.to_numpy().astype(np.float64), nan=0.0, posinf=1e300)


def load(ds: str, dry: bool) -> tuple[pl.DataFrame, dict[str, np.ndarray]]:
    """Test rows with labels and attempts, and the score of every method."""
    folder = ds if dry else f"F-{ds}"
    e0 = pl.read_parquet(R / f"exp_ensemble/{folder}_metis64_R20_e0/scores_test.parquet", columns=["t", "src", "dst", PRIMARY, f"{PRIMARY}_p"])
    lo, hi = e0["t"].min(), e0["t"].max()
    if dry:
        file = {"Tide-HI": "tide_HI", "Tide-LI": "tide_LI"}[ds]
        all_rows = pl.read_parquet(D / f"{file}.parquet", columns=["t", "src", "dst", "label", "attempt"])
    else:
        all_rows = pl.concat([pl.read_parquet(D / f"fresh_tx_{ds}.parquet", columns=["t", "src", "dst"]),
                              pl.read_parquet(D / f"fresh_tx_{ds}_labels.parquet", columns=["label", "attempt"])], how="horizontal")
    # the detector drops a few rows of the stream (for example zero amounts), so rows are matched by key and occurrence, in order
    key = ["t", "src", "dst"]
    occ = pl.col("t").cum_count().over(key).alias("occ")
    rows = (e0.select(key).with_columns(occ).join(all_rows.filter((pl.col("t") >= lo) & (pl.col("t") <= hi)).with_columns(occ), on=[*key, "occ"], how="left", maintain_order="left")
            .select(*key, "label", "attempt"))
    if rows["label"].null_count():
        raise ValueError(f"{ds}: test rows do not align with the stream")
    s = pl.read_parquet(R / f"v3/struct/{folder}_metis.parquet", columns=["a", "day", "p_struct"])
    x = e0.select("src", "dst", (pl.col("t") // e10.DAY).cast(pl.Int32).alias("day")).with_row_index("rid")
    j = (x.join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    p2 = np.clip(np.nan_to_num(e0[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0), 1e-300, 1.0)
    ps = np.clip(np.minimum(1.0, 2 * np.minimum(j["p1"].fill_null(1.0).to_numpy(), j["p2"].fill_null(1.0).to_numpy())), 1e-300, 1.0)
    ch = {"v2": clean(e0[PRIMARY]), "struct": -np.log(ps), "v3": -np.log(p2) - np.log(ps)}
    n = pl.scan_parquet(R / f"exp_nested/{folder}_metis64_w48/scores.parquet").select(COLS).filter((pl.col("t") >= lo) & (pl.col("t") <= hi)).collect()
    if n.height != e0.height or not ((n["t"] == e0["t"]) & (n["src"] == e0["src"])).all():
        raise ValueError(f"{ds}: the rows of exp_nested do not align")
    for c in COLS[2:]:
        ch[c] = clean(n[c].fill_null(0))
    rk = {c: e10.ranks(v) for c, v in ch.items()}
    scores = {"48h": ch["v2"], "rrf_core": e10.combine("rrf_core", ch, rk), "rrf_v2_v3": e10.combine("rrf_v2_v3", ch, rk)}
    for w in WINDOWS:
        f = pl.read_parquet(R / f"exp_ensemble/{folder}_metis64_R20_w{w}/scores_test.parquet", columns=["t", "src", PRIMARY])
        if f.height != e0.height or not ((f["t"] == e0["t"]) & (f["src"] == e0["src"])).all():
            raise ValueError(f"{ds} w{w}: rows do not align")
        scores[f"{w}h"] = clean(f[PRIMARY])
        scores[f"{w}h+v3"] = sum(1.0 / (e10.C + e10.ranks(x)) for x in (scores[f"{w}h"], ch["v3"]))
    scores["mix"] = sum(1.0 / (e10.C + r) for r in (rk["v2"], e10.ranks(scores["288h"]), rk["v3"], rk["s_choice"], rk["chain"]))
    return rows, scores


def clusters(rows: pl.DataFrame) -> np.ndarray:
    """Attempts for laundering rows, senders for the others."""
    a = rows["attempt"].to_numpy().astype(np.int64)
    s = rows["src"].to_numpy().astype(np.int64)
    key = np.where(a >= 0, a, a.max(initial=0) + 1 + s)
    return np.unique(key, return_inverse=True)[1]


def weighted_ap(order: np.ndarray, y: np.ndarray, w: np.ndarray) -> float:
    ys, ws = y[order], w[order]
    tp = np.cumsum(ws * ys)
    seen = np.cumsum(ws)
    keep = (ys == 1) & (ws > 0)
    return float(np.sum(ws[keep] * tp[keep] / seen[keep]) / max(tp[-1], 1e-12))


def difference(y, c, a, b, rng) -> list[float]:
    """95% paired bootstrap interval of AUPRC(a) - AUPRC(b)."""
    oa, ob = np.lexsort((np.arange(len(a)), -a)), np.lexsort((np.arange(len(b)), -b))
    k = c.max() + 1
    out = np.empty(REPLICATES)
    for i in range(REPLICATES):
        w = np.bincount(rng.integers(0, k, k), minlength=k)[c].astype(np.float64)
        out[i] = weighted_ap(oa, y, w) - weighted_ap(ob, y, w)
    return [float(np.quantile(out, 0.025)), float(np.quantile(out, 0.975))]


def hops(rows: pl.DataFrame) -> float:
    """The share of labelled outflows that follow a labelled inflow of the same account within 48 h."""
    pos = rows.filter(pl.col("label") == 1)
    i = pos.select(pl.col("dst").alias("a"), pl.col("t").alias("ti")).sort("ti")
    o = pos.select(pl.col("src").alias("a"), pl.col("t").alias("to")).sort("to")
    j = o.join_asof(i, left_on="to", right_on="ti", by="a", strategy="backward").drop_nulls("ti")
    return float(((j["to"] - j["ti"]) <= 48 * 60).mean()) if j.height else float("nan")


def evaluate(ds: str, dry: bool, rng) -> dict:
    rows, scores = load(ds, dry)
    y = rows["label"].to_numpy().astype(np.int8)
    c = clusters(rows)
    out = {"n": rows.height, "positives": int(y.sum()), "rate": float(y.mean()), "hops_within_48h": hops(rows), "methods": {m: e10.metrics(y, s) for m, s in scores.items()}}
    out["ci_288_minus_48"] = difference(y, c, scores["288h"], scores["48h"], rng)
    out["ci_mix_minus_48"] = difference(y, c, scores["mix"], scores["48h"], rng)
    print("%-20s pos %6d 48h-share %.2f  " % (ds, out["positives"], out["hops_within_48h"]) + "  ".join(f"{m} {v['auprc'] / out['rate']:.1f}" for m, v in out["methods"].items()) + f"  CI 288-48 [{out['ci_288_minus_48'][0]:+.4f}, {out['ci_288_minus_48'][1]:+.4f}]", flush=True)
    return out


def main() -> None:
    dry = "--dry" in sys.argv
    rng = np.random.default_rng(20261104)
    res: dict = {}
    if dry:
        for ds in ("Tide-HI", "Tide-LI"):
            res[ds] = evaluate(ds, True, rng)
        name = "report_dry.json"
    else:
        for fam, (normal, slow) in PAIRS.items():
            res[normal], res[slow] = evaluate(normal, False, rng), evaluate(slow, False, rng)
        v = {}
        for fam, (normal, slow) in PAIRS.items():
            a, b = res[normal], res[slow]
            r = lambda x: x["methods"]["288h"]["auprc"] / x["methods"]["48h"]["auprc"]
            v[fam] = {"P4": all(x["methods"]["mix"]["auprc"] >= x["methods"]["48h"]["auprc"] for x in (a, b)), "P1": a["ci_288_minus_48"][1] < 0, "P2": b["ci_288_minus_48"][0] > 0, "P3": r(b) > r(a), "ratio_normal": r(a), "ratio_slow": r(b)}
        res["verdict"] = {"per_family": v, "supported": all(x["P1"] and x["P2"] and x["P3"] for x in v.values()), "mix_supported": all(x["P4"] for x in v.values())}
        print(json.dumps(res["verdict"], indent=1))
        name = "report.json"
    out = R / "v4/tide_fresh"
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
