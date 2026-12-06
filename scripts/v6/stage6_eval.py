"""Evaluation of stage 6 (docs/PREREGISTRATION_STAGE6.md): the FaSTMAN-style ranking and MonLAD-W in the paired Tide test,
with the statistics of stage 4.

Per stream and method: AP at 48 h and 288 h on the test period (scikit-learn average precision, ties broken in time
order) and its lift. Per pair (normal, slowed; same seed and ratio): Delta = AP(288 h) - AP(48 h) in each stream and the
contrast C = Delta(slowed) - Delta(normal), with a 95% percentile interval from a cluster bootstrap (positives resampled
by laundering attempt, other transactions by sender; arms resampled independently; the two windows of one stream share
the weights), as in the primary analysis of stage 4.

Usage (from the repository root):
  bash scripts/run.sh scripts/v6/stage6_eval.py --dev      development pairs, seed 301 (labels already seen)
  bash scripts/run.sh scripts/v6/stage6_eval.py            stage 6 pairs, seeds 401-403 (reads the sealed labels once)
Output: results/v6/report_dev.json or report.json, and a table on stdout.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

from nna.data import registry

R = Path("results/v6")
METHODS = ("fastman", "monlad")
D = Path("data/processed")
HERE = Path(__file__).resolve().parents[1] / "v4"
REPLICATES = 2000
SEED = 20261207
WINDOWS = ("48", "288")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ev = _load("tide_fresh_eval")
e10 = ev.e10


def arm(ds: str) -> tuple[pl.DataFrame, dict[str, np.ndarray]]:
    """Test rows with labels and attempts, and the scores of every method and window ("fastman_48", ...)."""
    stream = pl.concat([pl.read_parquet(D / f"fresh_tx_{ds}.parquet", columns=["t", "src", "dst"]),
                        pl.read_parquet(D / f"fresh_tx_{ds}_labels.parquet", columns=["label", "attempt"])], how="horizontal")
    stream = stream.filter(pl.col("src") != pl.col("dst"))
    sc = {m: pl.read_parquet(R / m / f"F-{ds}.parquet") for m in METHODS}
    for m, x in sc.items():
        if x.height != stream.height or not ((x["t"] == stream["t"]) & (x["src"] == stream["src"])).all():
            raise ValueError(f"{ds}: the rows of {m} do not align with the stream")
    p = registry.periods_for(stream)
    day = stream["t"] // registry.DAY
    test = ((day >= p.val_end) & (day < p.test_end)).to_numpy()
    rows = stream.filter(pl.Series(test))
    scores = {f"{m}_{w}": sc[m][f"{m}_w{w}"].to_numpy()[test].astype(np.float64) for m in METHODS for w in WINDOWS}
    return rows, scores


def evaluate_arm(ds: str, rng) -> tuple[dict, dict[str, np.ndarray]]:
    rows, scores = arm(ds)
    y = rows["label"].to_numpy().astype(np.int8)
    c = ev.clusters(rows)
    orders = {w: np.lexsort((np.arange(len(s)), -s)) for w, s in scores.items()}
    k = c.max() + 1
    reps = {w: np.empty(REPLICATES) for w in scores}
    for i in range(REPLICATES):
        wt = np.bincount(rng.integers(0, k, k), minlength=k)[c].astype(np.float64)
        for w in scores:
            reps[w][i] = ev.weighted_ap(orders[w], y, wt)
    met = {w: e10.metrics(y, s) for w, s in scores.items()}
    rate = float(y.mean())
    out = {"n": rows.height, "positives": int(y.sum()), "rate": rate, "methods": met,
           "scored_share": {w: {"positives": float((s[y == 1] > 0).mean()), "others": float((s[y == 0] > 0).mean())}
                            for w, s in scores.items()}}
    print("%-22s pos %6d  " % (ds, out["positives"]) + "  ".join(f"{m} {v['auprc'] / rate:.2f}" for m, v in met.items()), flush=True)
    return out, reps


def main() -> None:
    dev = "--dev" in sys.argv
    seeds = (301,) if dev else (401, 402, 403)
    rng = np.random.default_rng(SEED)
    report = {"replicates": REPLICATES, "seed": SEED, "arms": {}, "pairs": {}}
    for s in seeds:
        for ratio in ("HI", "LI"):
            normal, slow = f"Tide-{ratio}-s{s}", f"Tide-{ratio}-slow-s{s}"
            (pn, rn), (ps, rs) = evaluate_arm(normal, rng), evaluate_arm(slow, rng)
            report["arms"][normal], report["arms"][slow] = pn, ps
            q = lambda x: [float(np.quantile(x, 0.025)), float(np.quantile(x, 0.975))]  # noqa: E731
            pair = {}
            for m in METHODS:
                L, S = f"{m}_288", f"{m}_48"
                d = lambda r: r["methods"][L]["auprc"] - r["methods"][S]["auprc"]  # noqa: E731
                pair[m] = {"delta_normal": d(pn), "delta_slowed": d(ps), "C": d(ps) - d(pn),
                           "ci_C": q((rs[L] - rs[S]) - (rn[L] - rn[S])),
                           "ci_delta_normal": q(rn[L] - rn[S]), "ci_delta_slowed": q(rs[L] - rs[S])}
                print("  %s-s%d %-8s C %+.2f pp [%+.2f, %+.2f]  delta normal %+.2f, slowed %+.2f" % (
                    ratio, s, m, 100 * pair[m]["C"], 100 * pair[m]["ci_C"][0], 100 * pair[m]["ci_C"][1],
                    100 * pair[m]["delta_normal"], 100 * pair[m]["delta_slowed"]), flush=True)
            report["pairs"][f"{ratio}-s{s}"] = pair
    f = R / ("report_dev.json" if dev else "report.json")
    f.write_text(json.dumps(report, indent=1))
    print(f"written {f}")


if __name__ == "__main__":
    main()
