"""Development study (validation periods of development datasets only): combination statistics."""
import numpy as np, polars as pl
from nna.data import registry
from nna.eval.protocol import transaction_metrics, period_of
from nna.scoring.combine import conformal_p, fisher

FAMILIES = {"flow": ["cons", "chain"], "novelty": ["fan_out", "fan_in", "s_choice"]}
COMPS = FAMILIES["flow"] + FAMILIES["novelty"]


def stats(P, idx):
    fam = {f: [COMPS.index(c) for c in cs] for f, cs in FAMILIES.items()}
    out = {"fisher_all": fisher(P)}
    out["tpm_0.05"] = (-np.log(np.where(P < 0.05, P, 1.0))).sum(1)
    out["flow_only"] = fisher(P[:, fam["flow"]])
    # family OR: each family's Fisher statistic turned into a p-value (conformal on calibration rows), min over families
    fp = []
    for f, cols in fam.items():
        tf = fisher(P[:, cols]); fp.append(conformal_p(tf[idx], tf))
    fp = np.column_stack(fp)
    out["family_min"] = -np.log(fp.min(1))
    out["family_fisher"] = fisher(fp)
    # omnibus: min over {flow, novelty, all} conformal p-values
    t_all = fisher(P); p_all = conformal_p(t_all[idx], t_all)
    out["omnibus"] = -np.log(np.minimum(fp.min(1), p_all))
    return out


rows = []
for name in ["HI-Small", "LI-Small", "TransXion"]:
    s = pl.read_parquet(f"results/exp_nested/{name}_metis64_w48/scores.parquet")
    df, _ = registry.load(name); p = registry.periods_for(df.filter(pl.col("src") != pl.col("dst")))
    s = s.filter(period_of(pl.col("t"), p) == "val")
    X = s.select(COMPS).fill_null(0).to_numpy(); y = s["label"].to_numpy()
    idx = np.arange(len(X))  # in-sample conformal calibration on the (unlabeled) validation traffic
    P = np.column_stack([conformal_p(X[:, j], X[:, j]) for j in range(X.shape[1])])
    for k, T in stats(P, idx).items():
        m = transaction_metrics(y, T)
        rows.append({"dataset": name, "stat": k, "auprc": m["auprc"], "p@100": m["p@100"], "r@1%": m["r@1%"]})
r = pl.DataFrame(rows)
pl.Config.set_tbl_rows(40); pl.Config.set_tbl_width_chars(200)
print(r.pivot(on="dataset", index="stat", values="auprc").with_columns(pl.col(pl.Float64).round(4)))
base = r.filter(pl.col("stat") == "fisher_all").select("dataset", pl.col("auprc").alias("b"))
print(r.join(base, on="dataset").with_columns((pl.col("auprc") / pl.col("b")).alias("rel"))
      .group_by("stat").agg(pl.col("rel").mean().round(3).alias("mean_rel_to_fisher"),
                            pl.col("rel").min().round(3).alias("worst_rel")).sort("mean_rel_to_fisher", descending=True))
