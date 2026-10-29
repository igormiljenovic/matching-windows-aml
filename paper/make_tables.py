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


if __name__ == "__main__":
    main()
