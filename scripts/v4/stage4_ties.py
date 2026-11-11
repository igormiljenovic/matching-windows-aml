"""Sensitivity analysis of stage 4 (docs/PREREGISTRATION_STAGE4.md, deviations, tie rule, 2026-11-11). Reads the sealed labels again.

The primary AP breaks ties by row order (time order of the test rows) before scikit-learn's average precision. Here tied scores
are grouped instead, which is scikit-learn's own rule: every positive in a group of equal scores gets the precision at the end of
the group. Per arm: AP of every method under both rules. Per pair: C of the detector, matching and count-adjusted matching with
grouped ties, and its 95% interval (2000 replicates, arms resampled independently as in the primary analysis, seed 20261113).

Usage: bash scripts/run.sh scripts/v4/stage4_ties.py         all eight pairs (seed 201 of stage 3 and seeds 202-204 of stage 4)
       bash scripts/run.sh scripts/v4/stage4_ties.py --dry   code test on seen Tide data, no fresh label is read
Output: results/v4/stage4/ties.json
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score

R = Path("results")
HERE = Path(__file__).parent
SEED = 20261113
REPLICATES = 2000
BOOT = ["48h", "288h", "match48", "match288", "match_m48", "match_m288"]
ALL = ["48h", "288h", "mix", "rrf_48_288", "match48", "match288", "match_m48", "match_m288"]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


se = _load("stage4_eval")
ev, e10 = se.ev, se.e10


def grouping(s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Descending order of the scores and a mask of the last position of every group of equal scores."""
    order = np.lexsort((np.arange(len(s)), -s))
    ss = s[order]
    return order, np.r_[ss[1:] != ss[:-1], True]


def grouped_ap(order: np.ndarray, end: np.ndarray, y: np.ndarray, w: np.ndarray) -> float:
    """Weighted average precision with tied scores grouped (equals scikit-learn's average_precision_score with sample_weight)."""
    yw = (w * y)[order]
    tp = np.cumsum(yw)[end]
    seen = np.cumsum(w[order])[end]
    gain = np.diff(np.r_[0.0, tp])
    ok = gain > 0
    return float(np.sum(gain[ok] * tp[ok] / seen[ok]) / max(tp[-1], 1e-12))


def arm(ds: str, dry: bool, rng) -> tuple[dict, dict[str, np.ndarray]]:
    rows, scores = se.arm(ds, dry)
    y = rows["label"].to_numpy().astype(np.int8)
    c = ev.clusters(rows)
    g = {m: grouping(scores[m]) for m in ALL}
    ones = np.ones(len(y))
    point = {m: {"row_order": e10.metrics(y, scores[m])["auprc"], "grouped": grouped_ap(*g[m], y, ones)} for m in ALL}
    if dry:  # the grouped AP must equal scikit-learn's own computation
        for m in ALL:
            ref = float(average_precision_score(y, scores[m]))
            assert abs(point[m]["grouped"] - ref) < 1e-9, (m, point[m]["grouped"], ref)
    k = c.max() + 1
    reps = {m: np.empty(REPLICATES) for m in BOOT}
    for i in range(REPLICATES):
        w = np.bincount(rng.integers(0, k, k), minlength=k)[c].astype(np.float64)
        for m in BOOT:
            reps[m][i] = grouped_ap(*g[m], y, w)
    out = {"rate": float(y.mean()), "ap": point}
    print(ds, json.dumps(out), flush=True)
    return out, reps


def main() -> None:
    global REPLICATES
    dry = "--dry" in sys.argv
    if dry:
        REPLICATES = 20
    out_file = R / ("v4/stage4/ties_dry.json" if dry else "v4/stage4/ties.json")
    if out_file.exists() and not dry:
        raise SystemExit(f"{out_file} exists: the labels are read once for this analysis")
    rng = np.random.default_rng(SEED)
    res: dict = {"pairs": {}, "arms": {}}
    plan = [("dry", "HI", ("Tide-HI", "Tide-LI"))] if dry else [
        (seed, ratio, (f"Tide-{ratio}-s{seed}", f"Tide-{ratio}-slow-s{seed}")) for seed in ("201", "202", "203", "204")
        for ratio in ("HI", "LI")]
    for seed, ratio, (a, b) in plan:
        (pa, ra), (pb, rb) = arm(a, dry, rng), arm(b, dry, rng)
        res["arms"][a], res["arms"][b] = pa, pb
        p = {}
        for key, (l, sh) in {"detector": ("288h", "48h"), "match": ("match288", "match48"),
                             "match_m": ("match_m288", "match_m48")}.items():
            for rule in ("row_order", "grouped"):
                p[f"C_{key}_{rule}"] = ((pb["ap"][l][rule] - pb["ap"][sh][rule]) - (pa["ap"][l][rule] - pa["ap"][sh][rule]))
            p[f"ci_C_{key}_grouped"] = se.ci((rb[l] - rb[sh]) - (ra[l] - ra[sh]))
        res["pairs"][f"{ratio}-s{seed}"] = p
        print(f"{ratio}-s{seed}", json.dumps(p), flush=True)
    out_file.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
