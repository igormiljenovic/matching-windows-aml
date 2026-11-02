"""Write docs/V3_EVALUATION.md: the permanent record of the frozen v3 evaluation (results/ is not in git).
All numbers in the tables come from results/v3/eval/*.json and results/v3/exploratory/*.json.
Usage (from the repository root): bash scripts/run.sh scripts/v3/exploratory/make_v3_doc.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl

R = Path("results")
EV = R / "v3" / "eval"
EX = R / "v3" / "exploratory"
ORDER = (["HI-Small", "LI-Small", "HI-Medium", "LI-Medium", "TransXion", "SAML-D", "Tide-HI", "Tide-LI", "ETH-Phishing", "PaySim", "Elliptic"]
         + [f"HI-Large-s{k}" for k in range(1, 7)] + [f"LI-Large-s{k}" for k in range(1, 7)] + ["AMLGentex-100k-s0", "AMLGentex-100k-s1"])
NEW = [n for n in ORDER if "-Large-" in n or n.startswith("AMLGentex")]
FAMILIES = {"HI-Large": [f"HI-Large-s{k}" for k in range(1, 7)], "LI-Large": [f"LI-Large-s{k}" for k in range(1, 7)],
            "AMLGentex": ["AMLGentex-100k-s0", "AMLGentex-100k-s1"]}
PRIMARY_P = "dbl_fisher_wo_fans_p"


def table(head: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


def load() -> dict:
    return {n: json.loads((EV / f"{n}.json").read_text()) for n in ORDER}


def level(d: dict) -> dict:
    return d["tx"] if d["level"] == "tx" else d["account"]


def sign(ci: list[float] | None) -> str:
    if ci is None:
        return "n/a"
    return "better" if ci[0] > 0 else ("worse" if ci[1] < 0 else "tie")


def v2_vs_best(d: dict) -> list[float] | None:
    b = d["best_baseline"]
    return d["diff"][f"v2 - {b}"]["ci"] if f"v2 - {b}" in d["diff"] else None


def all_results(E: dict) -> str:
    rows = []
    for n in ORDER:
        d = E[n]; m = level(d); b = d["best_baseline"]; rate = d["positives"] / d["n"]; a = d["answers"]
        bh = d.get("bh_q0.1")
        fmt_bh = (lambda k: f"{bh[k]['alerts']}/{bh[k]['true']}") if bh else (lambda k: "n/a")
        yn = lambda x: "y" if x else "n"
        rows.append([n, d["level"], f"{d['n']:,}", f"{d['positives']:,}", f"{100 * rate:.3f}", f"{m['v2']['auprc']:.4f}", f"{m['v3']['auprc']:.4f}", f"{m['v3_flat']['auprc']:.4f}",
                     f"{b}: {m[b]['auprc']:.4f}", f"{m['v2']['auprc'] / rate:.1f}", f"{m['v2']['r@1%']:.3f}", f"{m['v3']['r@1%']:.3f}", f"{m['v2']['p@100']:.2f}", f"{m['v3']['p@100']:.2f}",
                     fmt_bh("v2"), fmt_bh("v3"), sign(v2_vs_best(d)), f"{yn(a['Q1_structure_adds'])}/{yn(a['Q1_recall'])}", f"{yn(a['Q2_nesting_matters'])}/{yn(a['Q2_recall'])}",
                     f"{yn(a['Q3_beats_best_baseline'])}/{yn(a['Q3_recall'])}"])
    return table(["dataset", "level", "test rows", "pos", "rate %", "v2", "v3", "v3 flat", "best baseline", "v2 lift", "R@1% v2", "R@1% v3", "P@100 v2", "P@100 v3",
                  "BH v2", "BH v3", "v2 vs best", "Q1", "Q2", "Q3"], rows)


def answers(E: dict) -> str:
    keys = [("Q1 v3 > v2", "Q1_structure_adds", "Q1_recall"), ("Q2 v3 nested > v3 flat", "Q2_nesting_matters", "Q2_recall"), ("Q3 v3 > best baseline", "Q3_beats_best_baseline", "Q3_recall")]
    rows = []
    for name, ka, kr in keys:
        row = [name, f"{sum(E[n]['answers'][ka] for n in NEW)}/{len(NEW)}", f"{sum(E[n]['answers'][kr] for n in NEW)}/{len(NEW)}"]
        for f in FAMILIES.values():
            row.append(f"{sum(E[n]['answers'][ka] for n in f)}/{len(f)}, {sum(E[n]['answers'][kr] for n in f)}/{len(f)}")
        rows.append(row)
    return table(["question (CI lower bound > 0)", "AUPRC, all new", "recall@1%, all new", *[f"{k}: AUPRC, recall" for k in FAMILIES]], rows)


def families(E: dict) -> str:
    rows = []
    for name, f in {"HI-Medium": ["HI-Medium"], "LI-Medium": ["LI-Medium"], **FAMILIES}.items():
        tx = [level(E[n]) for n in f]
        mean = lambda m, k: float(np.mean([t[m][k] for t in tx]))
        lift = [level(E[n])["v2"]["auprc"] / (E[n]["positives"] / E[n]["n"]) for n in f]
        bh = lambda k, c: sum(E[n]["bh_q0.1"][k][c] for n in f)
        rows.append([name, len(f), f"{mean('v2', 'auprc'):.4f}", f"{mean('v3', 'auprc'):.4f}", f"{np.mean(lift):.1f} ({min(lift):.1f}-{max(lift):.1f})",
                     f"{mean('v2', 'r@1%'):.3f}", f"{mean('v3', 'r@1%'):.3f}", f"{mean('v2', 'p@100'):.2f}", f"{mean('v3', 'p@100'):.2f}",
                     f"{sum(sign(v2_vs_best(E[n])) == 'better' for n in f)}/{len(f)}", f"{sum(E[n]['answers']['Q3_beats_best_baseline'] for n in f)}/{len(f)}",
                     f"{bh('v2', 'alerts')}/{bh('v2', 'true')}", f"{bh('v3', 'alerts')}/{bh('v3', 'true')}"])
    return table(["family", "datasets", "v2 AUPRC", "v3 AUPRC", "v2 lift (range)", "R@1% v2", "R@1% v3", "P@100 v2", "P@100 v3", "v2 > best (CI)", "v3 > best (CI)", "BH v2", "BH v3"], rows)


def calibration() -> str:
    rows = []
    for r in json.loads((EX / "diag_large.json").read_text()):
        v = r["v2_p_share"]; s = r.get("struct_p_share", {})
        rows.append([r["dataset"], "; ".join(f"{100 * v[k]:.4f}" for k in ("0.001", "0.0001", "1e-06")), "; ".join(f"{100 * s[k]:.4f}" for k in ("0.001", "0.0001", "1e-06")) if s else "n/a",
                     f"{r['new_edge_neg']:.3f}", "in" if 5e-4 <= v["0.001"] <= 2e-3 else "OUT"])
    for n in FAMILIES["AMLGentex"]:
        e = pl.read_parquet(R / f"exp_ensemble/{n}_metis64_R20/scores_test.parquet", columns=["label", PRIMARY_P])
        p = np.nan_to_num(e[PRIMARY_P].to_numpy(), nan=1.0)[e["label"].to_numpy() == 0]
        s = {t: float(np.mean(p < t)) for t in (1e-3, 1e-4, 1e-6)}
        rows.append([n, "; ".join(f"{100 * s[t]:.4f}" for t in (1e-3, 1e-4, 1e-6)), "n/a", "n/a", "in" if 5e-4 <= s[1e-3] <= 2e-3 else "OUT"])
    return table(["dataset", "v2: % unlabelled below 1e-3; 1e-4; 1e-6", "struct: the same", "new-edge share (unlabelled)", "K3 band [0.05, 0.2]% at 1e-3"], rows)


def attempts() -> str:
    a = json.loads((EX / "diag_attempts.json").read_text())
    rows = []
    for s, r in a.items():
        p, q, b = r["patterns"]["all"], r["processed"], r["processed"]["blocks"]
        rows.append([s, f"{p['attempts']:,}", f"{p['tx']:,}", f"{p['n_mean']:.2f}", f"{p['span_days_median']:.1f}", f"{100 * p['span_over_16d']:.0f}%", f"{r['patterns']['first_day'][:10]} .. {r['patterns']['last_day'][:10]}",
                     f"{100 * q['pos_in_attempt']:.0f}%", f"{b['tx_per_attempt_in_test']:.2f}", f"{100 * b['share_of_attempt_in_test']:.0f}%", f"{100 * b['attempts_in_one_block']:.0f}%"])
    return table(["split", "attempts", "tx", "tx/attempt", "median span (days)", "span > 16 d", "pattern dates", "positives in attempts", "tx/attempt in a test period", "share of attempt in test", "attempts in one 16-day block (hypothetical for Medium, which is not cut)"], rows)


def tempo() -> str:
    t = {r["dataset"]: r for r in json.loads((EX / "diag_tempo.json").read_text())}
    strata = ("fast", "slow", "first", "none")
    rows = []
    groups = {"HI-Medium": ["HI-Medium"], "HI-Large": FAMILIES["HI-Large"], "LI-Medium": ["LI-Medium"], "LI-Large": FAMILIES["LI-Large"]}
    for name, ds in groups.items():
        m = lambda f: float(np.mean([f(t[d]) for d in ds]))
        rows.append([name, *[f"{m(lambda r: r['share'][s]):.3f}" for s in strata], *[f"{m(lambda r: r['v2'][s]):.3f}" for s in (*strata, 'all')], *[f"{m(lambda r: r['v3'][s]):.3f}" for s in (*strata, 'all')]])
    return table(["group", *[f"share {s}" for s in strata], *[f"v2 {s}" for s in (*strata, 'all')], *[f"v3 {s}" for s in (*strata, 'all')]], rows)


def adapter_order() -> str:
    """E1 of docs/PLAN_v4.md; only the datasets already audited."""
    rows = []
    for f in sorted((R / "v4" / "e1").glob("e1-10k-s*.json")):
        n = f.stem
        r = json.loads(f.read_text())
        a, b = r[f"AMLGentex-{n}"], r[f"AMLGentex-{n}-shuf"]
        ma, mb = a["metrics"], b["metrics"]
        pv = "dbl_fisher_wo_fans"
        rows.append([n, ma["_pos"], f"{100 * a['time']['pos_in_last_hour']:.0f}% / {100 * a['time']['neg_in_last_hour']:.0f}%", f"{100 * b['time']['pos_in_last_hour']:.0f}% / {100 * b['time']['neg_in_last_hour']:.0f}%",
                     f"{ma['midas_r']['auprc']:.4f} -> {mb['midas_r']['auprc']:.4f}", f"{ma['iforest']['auprc']:.4f} -> {mb['iforest']['auprc']:.4f}", f"{ma[pv]['auprc']:.4f} -> {mb[pv]['auprc']:.4f}",
                     f"{mb[pv]['r@1%']:.3f}", f"{mb['fan_in']['auprc']:.4f}", f"{100 * b['top']['models']['n:mutual']['share_of_top']:.0f}% of top, {100 * b['top']['models']['n:mutual']['share_of_all']:.0f}% of all"])
    return table(["dataset", "test positives", "last hour of the day, positives / normal: generator order", "the same: random order", "MIDAS-R AUPRC, generator -> random", "isolation forest", "v2", "v2 R@1% (random)", "raw fan_in AUPRC (random)", "normal model `mutual` in v2's top 1%"], rows)


def reproducibility() -> str:
    """E0 and E9 of docs/PLAN_v4.md."""
    r = json.loads((R / "v4" / "e9" / "result.json").read_text())
    v = r["v2_laptop_vs_server_HI_Small"]["test"]
    s = r["struct_HI_Small"]
    rows = [["v2 score, HI-Small test", "laptop vs server", f"{100 * v['identical_share']:.2f}%", f"{v['max_abs_diff']:.1e}", "identical to 6 decimals"]]
    for k, x in s.items():
        rows.append([f"`p_struct`, HI-Small, {x['same_keys'] and 'same rows'}", k, f"{100 * x['p_identical']:.2f}%", f"{x['max_abs_diff_p']:.4f} (up to {x['max_ratio_p']:.0f} times)", "the raw structural score is identical on all rows"])
    return table(["output", "compared", "identical rows", "largest difference", "note"], rows)


def decomposition() -> str:
    t = {r["dataset"]: r for r in json.loads((EX / "diag_tempo.json").read_text())}
    S = ("fast", "slow", "first", "none")

    def mean(names, model):
        return ({m: np.mean([t[n]["share"][m] for n in names]) for m in S}, {m: np.mean([t[n][model][m] for n in names]) for m in S}, np.mean([t[n][model]["all"] for n in names]))
    rows = []
    for pre, base in (("HI", "HI-Medium"), ("LI", "LI-Medium")):
        for tag, ks in (("all six segments", range(1, 7)), ("without s2, s4", (1, 3, 5, 6))):
            for model in ("v2", "v3"):
                s0, r0, a0 = mean([base], model)
                s1, r1, a1 = mean([f"{pre}-Large-s{k}" for k in ks], model)
                A = sum(s1[m] * r0[m] for m in S); B = sum(s0[m] * r1[m] for m in S); d = a0 - a1
                lo, hi = sorted(((a0 - A) / d, (B - a1) / d))
                rows.append([pre, tag, model, f"{a0:.3f}", f"{a1:.3f}", f"{100 * lo:.0f}-{100 * hi:.0f}%"])
    return table(["splits", "segments", "score", "recall@1% Medium", "recall@1% Large", "share of the drop from changed stratum shares"], rows)


TEMPLATE = """# Evaluation of frozen v3

Permanent record of the v3 evaluation; `results/` is not in git. Generated by `scripts/v3/exploratory/make_v3_doc.py`
from the stored outputs, so the tables must not be edited by hand. Status: finished, nothing here changes frozen v1 or v2.

## 1. Protocol as frozen

Tag `frozen-v3`, commit 64e931b, 2026-10-30 00:05 +0100, before any of the new datasets was generated or downloaded.
The protocol is in the docstring of `scripts/v3/evaluate_v3.py` and in the commit message.

- v3 = Fisher of the frozen v2 p-value and the structural p-value of `nna.scoring.structural`.
- Q1 v3 > v2, Q2 v3 nested > v3 flat, Q3 v3 > best of MIDAS-R, FlowScope, isolation forest; each by AUPRC and by recall at 1% of the test rows.
- "Yes" means that the lower bound of the 95% paired bootstrap CI of the difference is above 0 (1000 replicates, attempt clusters).
- New data: IBM HI-Large and LI-Large cut into 16-day segments (rule in `scripts/v3/segment_large.py`), AMLGentex 100k, seeds 0 and 1. The 11 datasets of the paper are reported as seen.

## 2. Execution and deviations

- A first attempt on the author's laptop was stopped by a broken download of HI-Large and a Windows Update restart on 2026-10-30. Nothing from that attempt is used.
- **Hardware.** The run moved to the author's server (Xeon Gold 5412U, 48 threads, 251 GB RAM, other services running). Frozen code unchanged (`git status` clean at `frozen-v3`).
- **Order.** Four parallel lanes (`scripts/v3/server/lane.sh`) instead of the sequential `scripts/v3/start_v3.sh`; same frozen scripts, only the order of the datasets differs. Start 2026-10-31 14:28, lanes finished 17:02, 23:58, 00:10 and 04:06. No failures.
- **Python.** 3.11.16 on the server, 3.11.2 on the laptop, the same pinned packages (`scripts/v3/server/req_*.txt`).
- **Seen datasets.** The v2 and baseline outputs of the 11 datasets of the paper were computed on the laptop on 21-23 October and copied to the server (`skip ... exists` in `lane_paper.log`). The structural part of v3 was computed on the server for all 25 datasets. So the v3 run gives **no evidence of reproducibility across machines**; that test is E9 in `docs/PLAN_v4.md`.
- **Simulator versions.** Frozen v2 outputs of HI-Medium, LI-Medium, PaySim, Elliptic, HI-Small, LI-Small, TransXion and SAML-D predate the implementation-only simulator change of 2026-10-22 (commit 564f397, recorded in `docs/PREREGISTRATION.md`); all later outputs use it.
- **Verification.** On 2026-11-02 all `scores_test.parquet` and `results/v3/` were compared with the server by checksum: identical. The server was then cleaned, so `exp_nested`, `exp_flowscope` and the processed Large and AMLGentex data no longer exist. The stored AUPRC CI of v2 against the best baseline is in the evaluation JSON; recall differences of v2 against baselines cannot be recomputed without rerunning the baselines.

## 3. Results

### New datasets by family (Medium for comparison)

{families}

Segments are not independent replications: there are two simulations, HI and LI share nearly the same background traffic, and the AMLGentex seeds share a configuration. Read the results by family rather than by counting datasets.

### Answers to the frozen questions

{answers}

The 14/14 for recall is overstated: on AMLGentex recall of v3 is below the chance level of 1%.

### All datasets

Q1, Q2, Q3 are AUPRC/recall@1%. BH: alerts/true alerts at q = 0.1. "v2 vs best": 95% CI of the AUPRC difference.

{all_results}

## 4. Exploratory analyses (after the labels were seen)

These analyses change no frozen result, and their conclusions are hypotheses. Scripts: `scripts/v3/exploratory/`.

### Are attempts cut or slower? (`diag_attempts.py`)

{attempts}

The raw `Patterns` files and the processed tables agree exactly, so this is not a join bug. Attempts have the same size in all splits but last about six times longer in Large. The pattern dates also span about six times longer, which suggests (not shown) that the generator scales attempt duration with the length of the simulation. Which tempo is more realistic is unknown.

### Is tempo the cause of the drop? (`diag_tempo.py`)

Recall in the top 1% of the test rows by stratum. fast: previous transaction of the attempt at most 48 h earlier; slow: more than 48 h; first: no earlier transaction of the attempt in this dataset; none: labelled but in no attempt. Means over segments.

{tempo}

If tempo were the whole cause, recall within a stratum would be similar in Medium and Large. It is not. Fixing the recall of one split and the shares of the other gives this bound on the share of the drop that the changed shares explain:

{decomposition}

Limits: strata are not pure (48 h can mean 2 h or 40 h), segmentation turns some transactions into "first", and this measures recall at 1%, while the larger AUPRC drop at the top of the list stays unexplained. The threshold of 48 h was chosen before these numbers were seen.

### Calibration on the test period (`diag_large.py`)

{calibration}

The share of p-values is computed on unlabelled rows, and labels cannot prove those rows normal. v2 leaves the pre-registered K3 band on segments with disturbed traffic (higher new-edge share), and BH floods coincide with them. On AMLGentex the band holds at 1e-3, but the share below 1e-6 is far above nominal, which fits its false BH alerts. Structural p-values are anti-conservative in the tail, the probable cause of the v3 BH alarms (not established).

### Reproducibility (`docs/PLAN_v4.md`, E0 and E9)

{reproducibility}

v2 reproduces across machines up to floating-point noise, and on the same machine exactly (Tide-HI rerun). **`p_struct` does not reproduce even on the same machine**: `scripts/v3/run_struct.py` draws its calibration subsample with a random mask over rows whose order depends on the group-by of polars, so each run calibrates against slightly different rows. The raw structural score is not affected. On HI-Small the AUPRC of v3 moves from 0.0956 to 0.0930 between runs and recall at 1% stays the same, so differences of a few percent in the AUPRC of v3 are within this noise. The frozen results stay as they are. New code must sort before such a draw.

### Why AMLGentex looks as it does (`scripts/v4/e1_audit.py`)

The adapter of the frozen v3 evaluation spreads the transactions of each daily step over the day in the order of the generator, and the generator writes the alert transactions after all normal ones. **So nearly all positives of the frozen AMLGentex datasets fall into the last hour of the day, which leaks the label to anything that sees the time of day or hourly bursts.** The frozen results stay as they are; this is a limitation of them. Audit on small datasets of the same template (10k accounts instead of 100k), the same dataset in generator order and in random order within each step:

{adapter_order}

- The rule fixed before the first run called the win of MIDAS-R "largely an artefact" at a drop of at least 50%. The drop is 33-59% (mean 46%), so it is **partly** an artefact: MIDAS-R stays ahead of v2 with the random order, but by far less than the 4-5 times of the frozen result. This was not measured at 100k accounts.
- v2 is unaffected by the order, and its recall stays below chance, so that weakness is real. Its top 1% is filled by the normal model `mutual` (a loan repaid with exactly the same amount), which looks like a perfect pass-through flow. The laundering of this generator shows mainly in new counterparties and fan-in.
"""


def main() -> None:
    E = load()
    text = TEMPLATE.format(families=families(E), answers=answers(E), all_results=all_results(E), attempts=attempts(), tempo=tempo(), decomposition=decomposition(), calibration=calibration(), adapter_order=adapter_order(), reproducibility=reproducibility())
    Path("docs/V3_EVALUATION.md").write_text(text, encoding="utf-8")
    print(f"written, {len(text)} characters")


if __name__ == "__main__":
    main()
