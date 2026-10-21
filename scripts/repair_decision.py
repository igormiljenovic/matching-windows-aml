"""Apply the pre-registered repair decision rule (validation periods of the six seen datasets)."""
from pathlib import Path

import polars as pl

R = Path(__file__).resolve().parents[1] / "results" / "exp_ensemble"
CANDIDATES = ["ens_fisher", "dbl_fisher", "dbl_fisher_wo_fan_out", "dbl_fisher_wo_fans", "dbl_omni"]
SIMPLICITY = {"dbl_fisher_wo_fans": 0, "dbl_fisher_wo_fan_out": 1, "dbl_fisher": 2, "ens_fisher": 2, "dbl_omni": 3}
rows = []
for ds in ["HI-Small", "LI-Small", "TransXion", "SAML-D", "Tide-HI", "Tide-LI"]:
    for period in ("val", "test"):
        m = pl.read_csv(R / f"{ds}_metis64_R20_repair" / f"metrics_{period}.csv").filter(pl.col("score").is_in(CANDIDATES))
        rows += [{"dataset": ds, "period": period, "score": r["score"], "auprc": r["auprc"]} for r in m.iter_rows(named=True)]
df = pl.DataFrame(rows)
pl.Config.set_tbl_width_chars(200); pl.Config.set_tbl_cols(10)
for period in ("val", "test"):
    t = df.filter(pl.col("period") == period)
    print(f"\n[{period}] AUPRC"); print(t.pivot(on="dataset", index="score", values="auprc").with_columns(pl.col(pl.Float64).round(4)))
v = df.filter(pl.col("period") == "val")
v = v.join(v.group_by("dataset").agg(pl.col("auprc").max().alias("best")), on="dataset").with_columns((pl.col("auprc") / pl.col("best")).alias("rel"))
rank = v.group_by("score").agg(pl.col("rel").mean().alias("mean_rel"), pl.col("rel").min().alias("worst_rel")).sort("mean_rel", descending=True)
print("\ndecision rule (validation):"); print(rank)
top = rank["mean_rel"][0]
ties = rank.filter(pl.col("mean_rel") >= top - 0.02)["score"].to_list()
print("winner:", min(ties, key=lambda s: SIMPLICITY[s]))
