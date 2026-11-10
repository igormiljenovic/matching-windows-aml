"""The evaluation of docs/PREREGISTRATION_STAGE4.md. Reads the sealed labels, so it runs once, after all runs have finished.

Usage (from the repository root):
  bash scripts/run.sh scripts/v4/stage4_eval.py               stage 4: seeds 202-204, six pairs
  bash scripts/run.sh scripts/v4/stage4_eval.py --reanalysis  the recorded reanalysis of stage 3 (seed 201), same statistics
  bash scripts/run.sh scripts/v4/stage4_eval.py --dry         the same code on the seen Tide data (Tide-HI, Tide-LI as one arm each),
                                                              to test it; no fresh label is read
Output: results/v4/stage4/report.json, reanalysis_s201.json or report_dry.json, and tables on stdout.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

R = Path("results")
HERE = Path(__file__).parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ev = _load("tide_fresh_eval")
ev.WINDOWS = [288]  # stage 4 has no 96 h runs
e10 = ev.e10
REPLICATES = 2000
SEED = 20261111
BOOT = ["48h", "288h", "mix", "rrf_48_288", "match48", "match288", "match_m48", "match_m288"]
MATCH = {"match48": "match_w48", "match288": "match_w288", "match_m48": "match_m_w48", "match_m288": "match_m_w288"}


def arm(ds: str, dry: bool) -> tuple[pl.DataFrame, dict[str, np.ndarray]]:
    rows, scores = ev.load(ds, dry)
    folder = ds if dry else f"F-{ds}"
    m = pl.read_parquet(R / f"v4/stage4/match/{folder}.parquet")
    key = ["t", "src", "dst"]
    occ = pl.col("t").cum_count().over(key).alias("occ")
    j = rows.select(key).with_columns(occ).join(m.with_columns(occ), on=[*key, "occ"], how="left", maintain_order="left")
    if j["match_w48"].null_count():
        raise ValueError(f"{ds}: the rows of the matching baseline do not align")
    for name, col in MATCH.items():
        scores[name] = j[col].to_numpy().astype(np.float64)
    scores["rrf_48_288"] = sum(1.0 / (e10.C + e10.ranks(scores[x])) for x in ("48h", "288h"))
    return rows, scores


def replicate_aps(y: np.ndarray, c: np.ndarray, scores: dict[str, np.ndarray], rng) -> dict[str, np.ndarray]:
    """AUPRC of every method in REPLICATES cluster-bootstrap replicates; the same weights for all methods."""
    orders = {m: np.lexsort((np.arange(len(scores[m])), -scores[m])) for m in BOOT}
    k = c.max() + 1
    out = {m: np.empty(REPLICATES) for m in BOOT}
    for i in range(REPLICATES):
        w = np.bincount(rng.integers(0, k, k), minlength=k)[c].astype(np.float64)
        for m in BOOT:
            out[m][i] = ev.weighted_ap(orders[m], y, w)
    return out


def ci(x: np.ndarray) -> list[float]:
    return [float(np.quantile(x, 0.025)), float(np.quantile(x, 0.975))]


def top100_attempts(y: np.ndarray, a: np.ndarray, s: np.ndarray) -> int:
    top = np.lexsort((np.arange(len(s)), -s))[:100]
    return int(len(np.unique(a[top][(y[top] == 1) & (a[top] >= 0)])))


def evaluate_arm(ds: str, dry: bool, rng) -> tuple[dict, dict[str, np.ndarray]]:
    rows, scores = arm(ds, dry)
    y = rows["label"].to_numpy().astype(np.int8)
    a = rows["attempt"].to_numpy().astype(np.int64)
    c = ev.clusters(rows)
    reps = replicate_aps(y, c, scores, rng)
    met = {m: e10.metrics(y, s) | {"attempts_top100": top100_attempts(y, a, s)} for m, s in scores.items()}
    best = max(met["48h"]["auprc"], met["288h"]["auprc"])
    out = {"n": rows.height, "positives": int(y.sum()), "rate": float(y.mean()), "hops_within_48h": ev.hops(rows), "methods": met,
           "delta_288_48": {"detector": ci(reps["288h"] - reps["48h"]), "match": ci(reps["match288"] - reps["match48"]),
                            "match_m": ci(reps["match_m288"] - reps["match_m48"])},
           "share_of_better_window": {"mix": met["mix"]["auprc"] / best, "rrf_48_288": met["rrf_48_288"]["auprc"] / best},
           "ci_mix_minus_rrf_48_288": ci(reps["mix"] - reps["rrf_48_288"]),
           "matched_share": {f"w{w}": {"positives": float((scores[f"match{w}"][y == 1] > 0).mean()),
                                        "others": float((scores[f"match{w}"][y == 0] > 0).mean())} for w in (48, 288)}}
    print("%-22s pos %6d hops48 %.2f  " % (ds, out["positives"], out["hops_within_48h"])
          + "  ".join(f"{m} {v['auprc'] / out['rate']:.1f}" for m, v in met.items() if m in BOOT), flush=True)
    return out, reps


def contrast(normal: dict[str, np.ndarray], slow: dict[str, np.ndarray], long: str, short: str) -> np.ndarray:
    """C = delta(slowed) - delta(normal) per replicate; the arms were resampled independently."""
    return (slow[long] - slow[short]) - (normal[long] - normal[short])


def pair_result(normal: dict[str, np.ndarray], slow: dict[str, np.ndarray], point: tuple[dict, dict]) -> dict:
    pn, ps = point
    d = lambda r, l, s: r["methods"][l]["auprc"] - r["methods"][s]["auprc"]  # noqa: E731
    cd, cm, cmm = contrast(normal, slow, "288h", "48h"), contrast(normal, slow, "match288", "match48"), contrast(normal, slow, "match_m288", "match_m48")
    r = {"C_detector": d(ps, "288h", "48h") - d(pn, "288h", "48h"), "ci_C_detector": ci(cd),
         "C_match": d(ps, "match288", "match48") - d(pn, "match288", "match48"), "ci_C_match": ci(cm),
         "C_match_m": d(ps, "match_m288", "match_m48") - d(pn, "match_m288", "match_m48"), "ci_C_match_m": ci(cmm),
         "ci_C_detector_minus_C_match": ci(cd - cm), "ci_C_detector_minus_C_match_m": ci(cd - cmm)}
    r["H1"] = r["ci_C_detector"][0] > 0
    return r


def h2_reading(pairs: dict, key: str) -> str:
    lo = [p[f"ci_{key}"][0] > 0 for p in pairs.values()]
    no = [p[f"ci_{key}"][0] <= 0 for p in pairs.values()]
    return "present" if all(lo) else "absent" if all(no) else "mixed"


def main() -> None:
    global REPLICATES
    dry, re = "--dry" in sys.argv, "--reanalysis" in sys.argv
    if dry:
        REPLICATES = 50  # a code test only
    name = "report_dry.json" if dry else "reanalysis_s201.json" if re else "report.json"
    out = R / "v4/stage4"
    if (out / name).exists() and not dry:
        raise SystemExit(f"{out / name} exists: the labels are read once")
    rng = np.random.default_rng(SEED)
    res: dict = {"arms": {}, "pairs": {}}
    if dry:  # one seen dataset per arm, only to exercise the code
        pairs = {"HI-LI(dry)": ("Tide-HI", "Tide-LI")}
    else:
        seeds = ["201"] if re else ["202", "203", "204"]
        pairs = {f"{r}-s{s}": (f"Tide-{r}-s{s}", f"Tide-{r}-slow-s{s}") for s in seeds for r in ("HI", "LI")}
    for p, (a, b) in pairs.items():
        (pa, ra), (pb, rb) = evaluate_arm(a, dry, rng), evaluate_arm(b, dry, rng)
        res["arms"][a], res["arms"][b] = pa, pb
        res["pairs"][p] = pair_result(ra, rb, (pa, pb))
        print(p, json.dumps({k: v for k, v in res["pairs"][p].items()}), flush=True)
    res["verdict"] = {"H1_supported": all(x["H1"] for x in res["pairs"].values()),
                      "H2_match": h2_reading(res["pairs"], "C_match"), "H2_match_m": h2_reading(res["pairs"], "C_match_m"),
                      "H3_mix_retains": {k: v["share_of_better_window"]["mix"] >= 0.8 for k, v in res["arms"].items()},
                      "H3_rrf_48_288_retains": {k: v["share_of_better_window"]["rrf_48_288"] >= 0.8 for k, v in res["arms"].items()}}
    print(json.dumps(res["verdict"], indent=1))
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
