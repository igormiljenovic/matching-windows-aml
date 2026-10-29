"""Post-hoc analyses for the paper revision (after the frozen-v2 evaluation; exploratory).

The pre-registered stopping rule forbids new *method* experiments after the freeze. Nothing here
changes the frozen detector or its reported results; these are diagnostics computed from the stored
frozen-v2 outputs (and, for the rule baseline, from the raw data) to answer reviewer questions:

  rule        simplest pass-through rule without any null model: rank each outflow by how closely its
              amount matches an inflow of the same account in the preceding 48 h (-min |log x - log y|);
              the matched inflow inherits the score
  raw_*       the frozen detector's raw component scores (no ensemble, no calibration)
  recent_only the frozen-v2 combination (Fisher over cons, chain, s_choice) calibrated only against the
              observed traffic of the 3 preceding days, i.e. without the null ensemble
  bh          Benjamini-Hochberg alerts of the frozen-v2 p-values at q = 0.1 on every dataset
  boot        sensitivity of the paired bootstrap: 1000 replicates, clusters = laundering attempt for
              attributed positives and sender account otherwise (accounts for account-level datasets)

Writes results/posthoc/posthoc.json and docs/posthoc_revision.md (copy the JSON to docs/posthoc_revision.json for the paper tables).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
from numba import njit
from sklearn.metrics import average_precision_score

from nna.data import registry
from nna.eval.bootstrap import paired_bootstrap
from nna.eval.protocol import DAY, period_of
from nna.scoring.combine import bh, conformal_p, fisher

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
PRIMARY = "dbl_fisher_wo_fans"
V2_COMPS = ["cons", "chain", "s_choice"]
REF_DAYS = 3
POOL_CAP = 1_000_000
N_BOOT = 1000
ORDER = ["HI-Medium", "LI-Medium", "ETH-Phishing", "HI-Small", "LI-Small", "TransXion", "SAML-D",
         "Tide-HI", "Tide-LI", "PaySim", "Elliptic"]


@njit(cache=True)
def _rule(t, src, dst, logx, n_acc, window, max_scan):
    n = len(t)
    out = np.zeros(n); inn = np.zeros(n)
    ring = np.full((n_acc, max_scan), -1, dtype=np.int32)
    head = np.zeros(n_acc, dtype=np.int64)
    for i in range(n):
        u = src[i]; v = dst[i]
        if u == v:
            continue
        best = 1e18; bj = -1
        for k in range(max_scan):
            j = ring[u, k]
            if j < 0 or t[i] - t[j] > window or t[j] > t[i]:
                continue
            d = abs(logx[i] - logx[j])
            if d < best:
                best = d; bj = j
        if bj >= 0:
            s = -np.log(max(best, 1e-4))  # closer match = larger score; floor at 0.01 % (cent rounding)
            s = s + 10.0  # keep "has a match" above "no match" (score 0) for every match closer than e^10
            out[i] = s
            if s > inn[bj]:
                inn[bj] = s
        ring[v, head[v] % max_scan] = i
        head[v] += 1
    return np.maximum(out, inn)


def rule_scores(df: pl.DataFrame) -> np.ndarray:
    n_acc = int(max(df["src"].max(), df["dst"].max()) + 1)
    amount = df["amount_usd"].to_numpy()
    if np.isnan(amount).all():
        return np.zeros(len(df))
    logx = np.log(np.maximum(np.nan_to_num(amount, nan=1e-2), 1e-2))
    return _rule(df["t"].to_numpy().astype(np.int64), df["src"].to_numpy().astype(np.int64),
                 df["dst"].to_numpy().astype(np.int64), logx, n_acc, 2 * DAY, 64)


def recent_only(X: np.ndarray, day: np.ndarray, days: list[int], seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Fisher over components, each calibrated against the previous REF_DAYS days of observed traffic,
    then the statistic calibrated the same way (the 'recent' half of the frozen-v2 double calibration)."""
    rng = np.random.default_rng(seed)
    stat = np.full(len(X), np.nan); pval = np.full(len(X), np.nan)
    for dd in days:
        ref_idx = np.nonzero((day >= dd - REF_DAYS) & (day < dd))[0]
        m = day == dd
        if len(ref_idx) < 100 or not m.any():
            continue
        if len(ref_idx) > POOL_CAP:
            ref_idx = rng.choice(ref_idx, POOL_CAP, replace=False)
        ref, ev = X[ref_idx], X[m]
        p_ref = np.column_stack([conformal_p(ref[:, j], ref[:, j]) for j in range(X.shape[1])])
        p_ev = np.column_stack([conformal_p(ref[:, j], ev[:, j]) for j in range(X.shape[1])])
        t_ref, t_ev = fisher(p_ref), fisher(p_ev)
        stat[m] = t_ev; pval[m] = conformal_p(t_ref, t_ev)
    return stat, pval


def to_accounts(src, dst, scores: dict[str, np.ndarray], name: str):
    d = pl.DataFrame({"src": src, "dst": dst, **scores})
    cols = list(scores)
    acc = pl.concat([d.select(pl.col("src").alias("id"), *cols), d.select(pl.col("dst").alias("id"), *cols)])
    acc = acc.group_by("id").agg(pl.col(cols).fill_null(0).fill_nan(0).max())
    lab = registry.account_labels(name)
    acc = acc.join(lab.select("id", pl.col("label").alias("_y")), on="id", how="left").with_columns(pl.col("_y").fill_null(0))
    return acc["_y"].to_numpy(), {c: acc[c].to_numpy() for c in cols}, acc["id"].to_numpy()


def ap(y, s) -> float:
    return float(average_precision_score(y, np.nan_to_num(s, nan=0.0, posinf=1e300)))


def run(name: str, crit: dict) -> dict:
    raw, spec = registry.load(name)
    p = registry.periods_for(raw.filter(pl.col("src") != pl.col("dst")))
    raw = raw.with_columns(pl.Series("rule", rule_scores(raw)))
    nested = pl.read_parquet(R / f"exp_nested/{name}_metis64_w48/scores.parquet",
                             columns=["t", "src", "dst", "label", "attempt", *V2_COMPS, "s_local_novel"])
    day = (nested["t"] // DAY).to_numpy()
    test_days = list(range(p.val_end, p.test_end))
    X = nested.select(V2_COMPS).fill_null(0).to_numpy()
    _, p_rec = recent_only(X, day, test_days)
    nested = nested.with_columns(pl.Series("recent_only", -np.log(np.maximum(np.nan_to_num(p_rec, nan=1.0), 1e-300))),
                                 pl.Series("recent_only_p", p_rec))
    is_test = period_of(pl.col("t"), p) == "test"
    nt = nested.filter(is_test)
    # the rule is computed on the raw table; align it with the scored rows (self-loops are absent from scores)
    rt = raw.filter(is_test & (pl.col("src") != pl.col("dst"))).select("t", "src", "dst", "rule")
    ens = pl.read_parquet(R / f"exp_ensemble/{name}_metis64_R20/scores_test.parquet")
    flat = pl.read_parquet(R / f"exp_ensemble/{name}_flat_R20/scores_test.parquet", columns=[PRIMARY])
    hsh = pl.read_parquet(R / f"exp_ensemble/{name}_hash64_R20/scores_test.parquet", columns=[PRIMARY])
    base = pl.read_parquet(R / f"exp_nested/{name}_metis64_w48/scores.parquet", columns=["t", "midas_r", "iforest"]).filter(is_test)
    if not (len(nt) == len(ens) == len(rt) == len(base)):
        raise ValueError(f"{name}: misaligned rows {len(nt)} {len(ens)} {len(rt)} {len(base)}")
    for a, b in ((nt, ens), (nt, rt)):
        if not (a["t"] == b["t"]).all() or not (a["src"] == b["src"]).all():
            raise ValueError(f"{name}: row order differs")
    fs = R / f"exp_flowscope/{name}/scores.parquet"
    scores = {
        PRIMARY: ens[PRIMARY].to_numpy(), "flat": flat[PRIMARY].to_numpy(), "hash": hsh[PRIMARY].to_numpy(),
        "rule": rt["rule"].to_numpy(), "recent_only": nt["recent_only"].to_numpy(),
        "raw_cons": nt["cons"].to_numpy(), "raw_chain": nt["chain"].to_numpy(),
        "raw_s_choice": nt["s_choice"].to_numpy(), "raw_s_local_novel": nt["s_local_novel"].to_numpy(),
        "ens_chain": ens["ens_chain"].to_numpy(), "ens_choice_only": ens["ens_choice_only"].to_numpy(),
        "dbl_fisher": ens["dbl_fisher"].to_numpy(), "ens_fisher": ens["ens_fisher"].to_numpy(),
        "midas_r": base["midas_r"].to_numpy(), "iforest": base["iforest"].to_numpy(),
    }
    if fs.exists():
        f = pl.read_parquet(fs).filter(is_test)
        scores["flowscope"] = np.maximum(f["flowscope_b10"].to_numpy(), f["flowscope_b50"].to_numpy()) \
            if len(f) == len(nt) else None
        if scores["flowscope"] is None:
            del scores["flowscope"]
    out = {"dataset": name, "level": spec.label_level}
    y_tx = nt["label"].to_numpy()
    normal = y_tx == 0
    out["recent_only_calibration"] = {"p<=0.001_normal": float(np.mean(nt["recent_only_p"].to_numpy()[normal] <= 1e-3))}
    if spec.label_level == "account":
        y, sc, clusters = to_accounts(nt["src"].to_numpy(), nt["dst"].to_numpy(), scores, name)
        out["bh_q0.1"] = None  # alerts are transactions, labels are accounts: not comparable
    else:
        y, sc = y_tx, scores
        att = nt["attempt"].fill_null(-1).to_numpy().astype(np.int64)
        src = nt["src"].to_numpy().astype(np.int64)
        clusters = np.where((y == 1) & (att >= 0), att, src.max() + 1 + src)
        bh_out = {}
        for key, pv in (("v2", ens[f"{PRIMARY}_p"].to_numpy()), ("recent_only", nt["recent_only_p"].to_numpy())):
            rej = bh(np.nan_to_num(pv, nan=1.0), 0.1)
            bh_out[key] = {"alerts": int(rej.sum()), "true": int(y[rej].sum())}
        out["bh_q0.1"] = bh_out
    out["positives"] = int(y.sum()); out["n"] = int(len(y))
    out["auprc"] = {k: ap(y, v) for k, v in sc.items()}
    best = crit["best_baseline"]
    best_key = "flowscope" if best.startswith("flowscope") else best
    comp = {k: sc[k] for k in (PRIMARY, best_key, "flat", "hash", "rule", "recent_only") if k in sc}
    bs = paired_bootstrap(y, {k: np.nan_to_num(v, nan=0.0, posinf=1e300) for k, v in comp.items()}, clusters, n_boot=N_BOOT)
    out["boot"] = {"clusters": "attempt/sender" if spec.label_level == "tx" else "account", "n_boot": N_BOOT,
                   "ci": {k: v["ci"] for k, v in bs["methods"].items()},
                   "diff": {k: v["ci"] for k, v in bs["diffs"].items() if k.startswith(PRIMARY)}}
    out["best_baseline"] = best_key
    return out


def main() -> None:
    names = sys.argv[1:] or ORDER
    crit = {d["dataset"]: d for d in json.loads((ROOT / "docs/final_criteria_v2.json").read_text())["datasets"]}
    outdir = R / "posthoc"; outdir.mkdir(exist_ok=True)
    f = outdir / "posthoc.json"
    res = json.loads(f.read_text()) if f.exists() else {}
    for n in names:
        print(f"== {n}", flush=True)
        res[n] = run(n, crit[n])
        f.write_text(json.dumps(res, indent=2))
        print(json.dumps(res[n], indent=1)[:3000], flush=True)
    lines = ["# Post-hoc analyses (after the frozen-v2 evaluation; exploratory, see scripts/posthoc_revision.py)", "",
             "| dataset | v2 | recent-only | rule | raw cons | raw chain | ens chain | ens choice | v2 + fans | "
             "BH v2 (alerts/true) | BH recent-only | recent-only p<=1e-3 | v2 vs best baseline (attempt clusters, 1000) |",
             "|" + "---|" * 13]
    for n in ORDER:
        if n not in res:
            continue
        r = res[n]; a = r["auprc"]
        bhv = r["bh_q0.1"]
        b1 = "n/a" if bhv is None else f"{bhv['v2']['alerts']}/{bhv['v2']['true']}"
        b2 = "n/a" if bhv is None else f"{bhv['recent_only']['alerts']}/{bhv['recent_only']['true']}"
        dk = f"{PRIMARY} - {r['best_baseline']}"
        dci = r["boot"]["diff"].get(dk)
        lines.append(f"| {n} | {a[PRIMARY]:.4f} | {a['recent_only']:.4f} | {a['rule']:.4f} | {a['raw_cons']:.4f} | "
                     f"{a['raw_chain']:.4f} | {a['ens_chain']:.4f} | {a['ens_choice_only']:.4f} | {a['dbl_fisher']:.4f} | "
                     f"{b1} | {b2} | {100 * r['recent_only_calibration']['p<=0.001_normal']:.3f}% | "
                     f"{'n/a' if dci is None else '[{:+.4f}, {:+.4f}]'.format(*dci)} |")
    (ROOT / "docs/posthoc_revision.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
