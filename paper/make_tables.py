"""Rows of Table II (test AUPRC with chance level, lift and every baseline), generated from
docs/final_criteria_v2.json so that no number in the paper is copied by hand."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIMARY = "dbl_fisher_wo_fans"
ROWS = [  # (key in criteria.json, name in the paper, role); \midrule after the last row of each group
    ("HI-Medium", "IBM HI-Medium", "held out"), ("LI-Medium", "IBM LI-Medium", "held out"),
    ("ETH-Phishing", "ETH phishing", "held out"), None,
    ("HI-Small", "IBM HI-Small", "development"), ("LI-Small", "IBM LI-Small", "development"),
    ("TransXion", "TransXion", "development"), ("SAML-D", "SAML-D", "seen"),
    ("Tide-HI", "Tide-HI", "seen"), ("Tide-LI", "Tide-LI", "seen"), None,
    ("PaySim", "PaySim", "control"), ("Elliptic", "Elliptic", "control"),
]


def num(x: float) -> str:
    return f"{x:.3f}" if x >= 0.0095 else f"{x:.4f}"


def lift(x: float) -> str:
    return f"{x:.1f}" if x < 10 else f"{x:.0f}"


def signed(x: float) -> str:
    return ("+" if x >= 0 else "$-$") + f"{abs(x):.3f}"


def main() -> None:
    crit = {d["dataset"]: d for d in json.loads((ROOT / "docs/final_criteria_v2.json").read_text())["datasets"]}
    lines = []
    for row in ROWS:
        if row is None:
            lines.append(r"\midrule")
            continue
        key, name, role = row
        d = crit[key]; a = d["auprc"]
        chance = d["positives"] / d["n"]
        base = {"MIDAS-R": a["midas_r"], "FlowScope": max(a["flowscope_b10"], a["flowscope_b50"]),
                "IForest": a["iforest"]}
        best = max(base, key=base.get)
        lo, hi = d["ci"][PRIMARY]["ci"]
        dlo, dhi = d["vs_best_baseline"]["ci"]
        ours = num(a[PRIMARY])
        if dlo > 0:
            ours = rf"\textbf{{{ours}}}"
        cells = [name, role, num(chance), ours, rf"\ci{{{num(lo)}}}{{{num(hi)}}}", lift(a[PRIMARY] / chance),
                 num(a["ens_fisher"]), num(a[f"{PRIMARY}_flat"]), num(a[f"{PRIMARY}_hash"])]
        cells += [rf"\underline{{{num(v)}}}" if k == best else num(v) for k, v in base.items()]
        cells.append(rf"\ci{{{signed(dlo)}}}{{{signed(dhi)}}}")
        lines.append(" & ".join(cells) + r" \\")
    out = Path(__file__).with_name("table_results.tex")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    posthoc_table()
    typology_table()


POSTHOC = [("HI-Medium", "HI-Medium"), ("LI-Medium", "LI-Medium"), ("ETH-Phishing", "ETH phishing"), None,
           ("HI-Small", "HI-Small"), ("LI-Small", "LI-Small"), ("TransXion", "TransXion"), ("SAML-D", "SAML-D"),
           ("Tide-HI", "Tide-HI"), ("Tide-LI", "Tide-LI")]


def posthoc_table() -> None:
    """Table III: post-hoc analyses (results/posthoc/posthoc.json, scripts/posthoc_revision.py)."""
    res = json.loads((ROOT / "docs/posthoc_revision.json").read_text())
    lines = []
    for row in POSTHOC:
        if row is None:
            lines.append(r"\midrule")
            continue
        key, name = row
        r = res[key]; a = r["auprc"]
        best = max(a[k] for k in ("raw_cons", "raw_chain", "ens_chain", "ens_choice_only"))
        comp = [num(a[k]) for k in ("raw_cons", "raw_chain", "ens_chain", "ens_choice_only")]
        comp = [rf"\textbf{{{c}}}" if a[k] == best and best > a[PRIMARY] else c
                for c, k in zip(comp, ("raw_cons", "raw_chain", "ens_chain", "ens_choice_only"))]
        b = r["bh_q0.1"]
        bh_cell = "--" if b is None else f"{b['v2']['alerts']}/{b['v2']['true']}"
        lines.append(" & ".join([name, num(a[PRIMARY]), num(a["recent_only"]), num(a["rule"]), *comp,
                                 num(a["dbl_fisher"]), bh_cell]) + r" \\")
    out = Path(__file__).with_name("table_posthoc.tex")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


TYPOLOGIES = ["STACK", "CYCLE", "RANDOM", "GATHER-SCATTER", "SCATTER-GATHER", "FAN-OUT", "BIPARTITE", "FAN-IN"]


def typology_table() -> None:
    """Table IV: share of laundering attempts with at least one transaction in the top 1% (held-out IBM)."""
    import csv
    vals = {}
    for d in ("HI-Medium", "LI-Medium"):
        with open(ROOT / f"results/exp_ensemble/{d}_metis64_R20/typology_test.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["score"] == PRIMARY:
                    vals[(d, r["pattern"])] = (float(r["attempt_det"]), float(r["txn_recall"]), int(r["attempts"]))
    lines = []
    for t in TYPOLOGIES:
        cells = [t.lower()]
        for d in ("HI-Medium", "LI-Medium"):
            det, rec, n = vals[(d, t)]
            cells += [f"{100 * det:.0f}", f"{100 * rec:.0f}", str(n)]
        lines.append(" & ".join(cells) + r" \\")
    out = Path(__file__).with_name("table_typology.tex")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
