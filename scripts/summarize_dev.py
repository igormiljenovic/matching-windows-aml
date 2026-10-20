"""Summarize the development robustness study (criterion K4) from results/exp_nested."""
from __future__ import annotations

from pathlib import Path

import polars as pl

R = Path(__file__).resolve().parents[1] / "results" / "exp_nested"
VARIANTS = {"base": "metis64_w48", "seed 1": "metis64_w48_s1", "seed 2": "metis64_w48_s2",
            "window 24h": "metis64_w24", "window 72h": "metis64_w72", "kappa 25": "metis64_w48_k25",
            "kappa 75": "metis64_w48_k75", "beta 0.25": "metis64_w48_b025", "beta 0.75": "metis64_w48_b075",
            "k 32": "metis32_w48_K32", "k 96": "metis96_w48_K96"}
SCORES = ["nested", "nested_fisher", "structure_only", "chain", "cons", "s_choice"]


def main() -> None:
    rows = []
    for ds in ("HI-Small", "LI-Small", "TransXion"):
        for v, suffix in VARIANTS.items():
            for period in ("val", "test"):
                f = R / f"{ds}_{suffix}" / f"metrics_{period}.csv"
                if not f.exists():
                    continue
                m = pl.read_csv(f).filter(pl.col("score").is_in(SCORES))
                rows += [{"dataset": ds, "variant": v, "period": period, "score": r["score"], "auprc": r["auprc"]}
                         for r in m.iter_rows(named=True)]
    df = pl.DataFrame(rows)
    pl.Config.set_tbl_rows(200); pl.Config.set_tbl_width_chars(220); pl.Config.set_tbl_cols(20)
    for period in ("val", "test"):
        t = df.filter((pl.col("period") == period) & (pl.col("score") == "nested"))
        print(f"\n[{period}] nested AUPRC by variant")
        print(t.pivot(on="dataset", index="variant", values="auprc").with_columns(pl.col(pl.Float64).round(4)))
    base = df.filter(pl.col("variant") == "base").select("dataset", "period", "score", pl.col("auprc").alias("b"))
    rel = df.join(base, on=["dataset", "period", "score"]).with_columns(((pl.col("auprc") / pl.col("b")) - 1).alias("rel"))
    seeds = rel.filter(pl.col("variant").str.starts_with("seed"))
    print("\nK4 seed variation |rel| (max over seeds), test period:")
    print(seeds.filter(pl.col("period") == "test").group_by("dataset", "score").agg(pl.col("rel").abs().max().round(3))
          .pivot(on="dataset", index="score", values="rel"))
    print("\nparameter sensitivity: nested, test, relative change vs base:")
    print(rel.filter((pl.col("period") == "test") & (pl.col("score") == "nested") & ~pl.col("variant").str.starts_with("seed"))
          .pivot(on="dataset", index="variant", values="rel").with_columns(pl.col(pl.Float64).round(3)))
    df.write_csv(R.parent / "dev_robustness.csv")


if __name__ == "__main__":
    main()
