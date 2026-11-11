"""Sensitivity analysis of stage 4 (docs/PREREGISTRATION_STAGE4.md, deviations, 2026-11-11). Reads the sealed labels again.

(a) Paired bootstrap: in every replicate the normal and the slowed stream of a pair get the same cluster weights (laundering
    attempts for labelled rows, senders for the others; a cluster present in one arm only is weighted in that arm), so the
    interval of the contrast C keeps the covariance between the arms. Within a stream all methods share the weights, as in the
    primary analysis, whose result (independent arms) stays primary.
(b) What the longer window changes for the matching: per stream and label, the share of test transactions whose number of
    candidate inflows (among the 64 most recent, as in the detector) grows from 48 h to 288 h, and whose matching score changes.

Usage: bash scripts/run.sh scripts/v4/stage4_paired.py   (all eight pairs: seed 201 of stage 3 and seeds 202-204 of stage 4)
       bash scripts/run.sh scripts/v4/stage4_paired.py --dry   code test on seen Tide data, no fresh label
Output: results/v4/stage4/paired.json
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
from numba import njit

R = Path("results")
HERE = Path(__file__).parent
SEED = 20261112
REPLICATES = 2000
METHODS = ["48h", "288h", "match48", "match288", "match_m48", "match_m288"]
MINUTE_PER_HOUR = 60


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


se = _load("stage4_eval")
ev = se.ev


@njit(cache=True)
def _candidates(t, src, dst, n_acc, w_short, w_long, max_scan):
    """Number of candidate inflows of each transaction as an outflow, at two windows (same rule as nna.baselines.matching)."""
    n = len(t)
    c1 = np.zeros(n, dtype=np.int32); c2 = np.zeros(n, dtype=np.int32)
    ring = np.full((n_acc, max_scan), -1, dtype=np.int32)
    head = np.zeros(n_acc, dtype=np.int64)
    for i in range(n):
        u = src[i]; v = dst[i]
        if u == v:
            continue
        for k in range(max_scan):
            j = ring[u, k]
            if j < 0 or t[j] > t[i]:
                continue
            gap = t[i] - t[j]
            if gap <= w_short:
                c1[i] += 1
            if gap <= w_long:
                c2[i] += 1
        ring[v, head[v] % max_scan] = i
        head[v] += 1
    return c1, c2


def candidates(ds: str, rows: pl.DataFrame, dry: bool = False) -> tuple[np.ndarray, np.ndarray]:
    m = pl.read_parquet(R / f"v4/stage4/match/{ds if dry else 'F-' + ds}.parquet", columns=["t", "src", "dst"])
    n_acc = int(max(m["src"].max(), m["dst"].max()) + 1)
    c1, c2 = _candidates(m["t"].to_numpy().astype(np.int64), m["src"].to_numpy().astype(np.int64),
                         m["dst"].to_numpy().astype(np.int64), n_acc, 48 * MINUTE_PER_HOUR, 288 * MINUTE_PER_HOUR, 64)
    key = ["t", "src", "dst"]
    occ = pl.col("t").cum_count().over(key).alias("occ")
    j = rows.select(key).with_columns(occ).join(m.with_columns(occ, pl.Series("c48", c1), pl.Series("c288", c2)),
                                                on=[*key, "occ"], how="left", maintain_order="left")
    if j["c48"].null_count():
        raise ValueError(f"{ds}: candidate counts do not align")
    return j["c48"].to_numpy(), j["c288"].to_numpy()


def cluster_keys(rows: pl.DataFrame) -> np.ndarray:
    """Attempt id (>= 0) for labelled rows, -1 - sender for the others: the same key means the same cluster in both arms."""
    a = rows["attempt"].to_numpy().astype(np.int64)
    s = rows["src"].to_numpy().astype(np.int64)
    y = rows["label"].to_numpy()
    return np.where((y == 1) & (a >= 0), a, -1 - s)


def describe(ds: str, rows: pl.DataFrame, scores: dict[str, np.ndarray], dry: bool = False) -> dict:
    y = rows["label"].to_numpy() == 1
    c48, c288 = candidates(ds, rows, dry)
    grows = np.minimum(c288, 64) > np.minimum(c48, 64)
    changed = scores["match288"] != scores["match48"]
    out = {}
    for lab, m in (("positives", y), ("others", ~y)):
        out[lab] = {"n": int(m.sum()), "no_candidate_48h": float((c48[m] == 0).mean()), "no_candidate_288h": float((c288[m] == 0).mean()),
                    "candidates_grow": float(grows[m].mean()), "capped_at_64_48h": float((c48[m] >= 64).mean()),
                    "median_candidates_48h": float(np.median(c48[m])), "median_candidates_288h": float(np.median(c288[m])),
                    "match_score_changes": float(changed[m].mean())}
    return out


def main() -> None:
    global REPLICATES
    dry = "--dry" in sys.argv  # code test on the seen Tide data (Tide-HI and Tide-LI as the two arms); no fresh label is read
    if dry:
        REPLICATES = 20
    out_file = R / ("v4/stage4/paired_dry.json" if dry else "v4/stage4/paired.json")
    if out_file.exists() and not dry:
        raise SystemExit(f"{out_file} exists: the labels are read once for this analysis")
    rng = np.random.default_rng(SEED)
    res: dict = {"pairs": {}, "arms": {}}
    plan = [("dry", "HI", ("Tide-HI", "Tide-LI"))] if dry else [
        (seed, ratio, (f"Tide-{ratio}-s{seed}", f"Tide-{ratio}-slow-s{seed}")) for seed in ("201", "202", "203", "204")
        for ratio in ("HI", "LI")]
    for seed, ratio, names in plan:
        arms = []
        for ds in names:
            rows, scores = se.arm(ds, dry)
            y = rows["label"].to_numpy().astype(np.int8)
            orders = {m: np.lexsort((np.arange(len(scores[m])), -scores[m])) for m in METHODS}
            res["arms"][ds] = describe(ds, rows, scores, dry) | {"n_positives": int(y.sum()), "rate": float(y.mean())}
            arms.append((y, cluster_keys(rows), orders))
        # attempts present in both arms
        att = [set(np.unique(k[k >= 0]).tolist()) for _, k, _ in arms]
        keys, inv = np.unique(np.concatenate([arms[0][1], arms[1][1]]), return_inverse=True)
        idx = (inv[: len(arms[0][1])], inv[len(arms[0][1]):])
        K = len(keys)
        reps = [{m: np.empty(REPLICATES) for m in METHODS} for _ in range(2)]
        for i in range(REPLICATES):
            wu = np.bincount(rng.integers(0, K, K), minlength=K).astype(np.float64)
            for a, (y, _, orders) in enumerate(arms):
                w = wu[idx[a]]
                for m in METHODS:
                    reps[a][m][i] = ev.weighted_ap(orders[m], y, w)
        n, s = reps
        C = {k: (s[l] - s[sh]) - (n[l] - n[sh]) for k, (l, sh) in
             {"detector": ("288h", "48h"), "match": ("match288", "match48"), "match_m": ("match_m288", "match_m48")}.items()}
        p = f"{ratio}-s{seed}"
        res["pairs"][p] = {
            "attempts": {"normal": len(att[0]), "slowed": len(att[1]), "shared": len(att[0] & att[1])},
            "ci_C_detector": se.ci(C["detector"]), "ci_C_match": se.ci(C["match"]), "ci_C_match_m": se.ci(C["match_m"]),
            "ci_C_detector_minus_C_match": se.ci(C["detector"] - C["match"]),
            "ci_C_detector_minus_C_match_m": se.ci(C["detector"] - C["match_m"]),
            "ci_delta_detector": {"normal": se.ci(n["288h"] - n["48h"]), "slowed": se.ci(s["288h"] - s["48h"])},
            "ci_delta_match_m": {"normal": se.ci(n["match_m288"] - n["match_m48"]), "slowed": se.ci(s["match_m288"] - s["match_m48"])},
            "ci_detector_minus_match_m_48h_normal": se.ci(n["48h"] - n["match_m48"]),
            "ci_detector_minus_match_m_288h_slowed": se.ci(s["288h"] - s["match_m288"]),
            "corr_delta_detector_between_arms": float(np.corrcoef(n["288h"] - n["48h"], s["288h"] - s["48h"])[0, 1]),
        }
        print(p, json.dumps(res["pairs"][p]), flush=True)
        for ds in names:
            print(ds, json.dumps(res["arms"][ds]), flush=True)
    out_file.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
