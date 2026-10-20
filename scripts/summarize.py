"""Collect experiment outputs into results/summary.md (test period unless noted)."""
from __future__ import annotations

from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
METRICS = ["auprc", "auroc", "p@100", "p@1000", "r@1%"]


def fmt(df: pl.DataFrame) -> str:
    cols = df.columns
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for row in df.iter_rows():
        lines.append("| " + " | ".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in row) + " |")
    return "\n".join(lines)


def main_table(split: str) -> str:
    m = pl.read_csv(R / f"exp_nested/{split}_metis64_w48/metrics_test.csv")
    fs = R / f"exp_flowscope/{split}/metrics_test.csv"
    ens = R / f"exp_ensemble/{split}_metis64_R5/metrics_test.csv"
    parts = [m]
    if fs.exists():
        parts.append(pl.read_csv(fs))
    if ens.exists():
        parts.append(pl.read_csv(ens))
    t = pl.concat(parts, how="diagonal_relaxed").select("score", "pos", *METRICS)
    return fmt(t)


def ablation_table(split: str) -> str:
    rows = []
    for d in sorted((R / "exp_nested").glob(f"{split}_*_w48")):
        m = pl.read_csv(d / "metrics_test.csv").filter(pl.col("score").is_in(["nested", "choice_only"]))
        r = {"regions": d.name.removeprefix(f"{split}_").removesuffix("_w48")}
        for row in m.iter_rows(named=True):
            r[f"{row['score']}_auprc"] = row["auprc"]; r[f"{row['score']}_r@1%"] = row["r@1%"]
        rows.append(r)
    return fmt(pl.DataFrame(rows))


def ensemble_table(split: str) -> str:
    rows = []
    for d in sorted((R / "exp_ensemble").glob(f"{split}_*_R5")):
        m = pl.read_csv(d / "metrics_test.csv").row(0, named=True)
        f = pl.read_csv(d / "fdr_test.csv")
        c = pl.read_csv(d / "calibration_test.csv")
        r = {"null": d.name.removeprefix(f"{split}_").removesuffix("_R5"), "auprc": m["auprc"], "p@100": m["p@100"]}
        for q in (0.01, 0.1):
            fr = f.filter(pl.col("q") == q).row(0, named=True)
            r[f"alerts@q{q}"] = fr["alerts"]; r[f"prec@q{q}"] = fr["precision"]
        for a in (1e-2, 1e-3):
            r[f"normal_p<={a}"] = c.filter(pl.col("alpha") == a)["observed_normal"][0]
        rows.append(r)
    return fmt(pl.DataFrame(rows))


def typology_table(split: str) -> str:
    t = pl.read_csv(R / f"exp_nested/{split}_metis64_w48/typology_test.csv")
    return fmt(t.pivot(on="score", index="pattern", values="attempt_det"))


def main() -> None:
    out = ["# Results summary (test period, days 7-9)\n"]
    for split in ("HI-Small", "LI-Small"):
        if not (R / f"exp_nested/{split}_metis64_w48").exists():
            continue
        out += [f"## {split}\n", "### Main comparison (transaction level)\n", main_table(split), "",
                "### Region-model ablation (rolling calibration)\n", ablation_table(split), "",
                "### Ensemble calibration: alerts and calibration on normal traffic\n", ensemble_table(split), "",
                "### Attempt detection at 1% alert budget\n", typology_table(split), ""]
    (R / "summary.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
