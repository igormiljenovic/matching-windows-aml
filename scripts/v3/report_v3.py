"""Summary of the v3 evaluation (results/v3/eval/*.json) -> results/v3/report.md."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "results" / "v3" / "eval"


def yn(x: bool) -> str:
    return "yes" if x else "no"


def main() -> None:
    rows = [json.loads(f.read_text()) for f in sorted(EV.glob("*.json"))]
    new = [r for r in rows if "-Large-s" in r["dataset"] or r["dataset"].startswith("AMLGentex")]
    lines = ["# v3 evaluation", "",
             "Q1: v3 > v2 (structure adds), Q2: v3 nested > v3 flat (three levels matter), "
             "Q3: v3 > best baseline; each answered by AUPRC and by recall at 1% of test rows: yes = lower bound of the 95% paired bootstrap CI of the difference > 0 (1000 replicates, attempt clusters).", "",
             "| dataset | level | v2 | v3 | v3 flat | best baseline | r@1% v2 | r@1% v3 | BH v2 | BH v3 | Q1 AUPRC/recall | Q2 AUPRC/recall | Q3 AUPRC/recall |",
             "|" + "---|" * 13]
    for r in rows:
        lv = "tx" if r["level"] == "tx" else "account"
        m = r[lv]
        b = r["best_baseline"]
        bh = r.get("bh_q0.1", {})
        fmt_bh = lambda k: f"{bh[k]['alerts']}/{bh[k]['true']}" if k in bh else "n/a"
        a = r["answers"]
        lines.append(f"| {r['dataset']} | {lv} | {m['v2']['auprc']:.4f} | {m['v3']['auprc']:.4f} | {m['v3_flat']['auprc']:.4f} | "
                     f"{b}: {m[b]['auprc']:.4f} | {m['v2']['r@1%']:.3f} | {m['v3']['r@1%']:.3f} | {fmt_bh('v2')} | {fmt_bh('v3')} | "
                     f"{yn(a['Q1_structure_adds'])}/{yn(a['Q1_recall'])} | {yn(a['Q2_nesting_matters'])}/{yn(a['Q2_recall'])} | "
                     f"{yn(a['Q3_beats_best_baseline'])}/{yn(a['Q3_recall'])} |")
    if new:
        lines += ["", f"New held-out datasets: {len(new)}"]
        for q in ("Q1_structure_adds", "Q1_recall", "Q2_nesting_matters", "Q2_recall", "Q3_beats_best_baseline", "Q3_recall"):
            lines.append(f"- {q}: {sum(r['answers'][q] for r in new)}/{len(new)}")
    out = ROOT / "results" / "v3" / "report.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
