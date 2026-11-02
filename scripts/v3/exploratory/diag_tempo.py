"""EXPLORATORY, after the v3 freeze; changes no method and no frozen result.
Attempts have the same size in Medium and Large but last about six times longer in Large. Does that explain why v2 is weaker there?
Recall in the top 1% of the test rows by the time since the previous transaction of the same attempt:
  fast  = the previous transaction of the attempt came at most 48 h earlier
  slow  = it came more than 48 h earlier
  first = no earlier transaction of the attempt in this dataset
  none  = labelled, in no attempt (control: its timing is unknown)
If tempo is the cause, each stratum has a similar recall in Medium and Large and only the shares of the strata differ.
Usage (from the repository root): bash scripts/run.sh scripts/v3/exploratory/diag_tempo.py [DATASET ...]
Output: results/v3/exploratory/diag_tempo.json and a table on stdout."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

from nna.data import registry
from nna.eval.protocol import period_of

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
DEFAULT = ["HI-Medium", "LI-Medium"] + [f"HI-Large-s{k}" for k in range(1, 7)] + [f"LI-Large-s{k}" for k in range(1, 7)]
FAST_MIN = 48 * 60
STRATA = ("fast", "slow", "first", "none")


def diagnose(name: str) -> dict:
    df, _ = registry.load(name)
    df = df.filter(pl.col("src") != pl.col("dst"))
    p = registry.periods_for(df)
    df = df.with_row_index("rid")
    prev = (df.filter((pl.col("label") == 1) & (pl.col("attempt") >= 0)).sort("t", maintain_order=True)
            .with_columns((pl.col("t") - pl.col("t").shift(1).over("attempt")).alias("gap")).select("rid", "gap"))
    test = (df.with_columns(period_of(pl.col("t"), p).alias("period"), (pl.col("t") // 1440).cast(pl.Int32).alias("day"))
            .filter(pl.col("period") == "test").join(prev, on="rid", how="left", maintain_order="left"))
    y = test["label"].to_numpy() == 1
    in_att = test["attempt"].to_numpy() >= 0
    gap = test["gap"].to_numpy().astype(np.float64)
    masks = {"fast": y & in_att & (gap <= FAST_MIN), "slow": y & in_att & (gap > FAST_MIN), "first": y & in_att & np.isnan(gap), "none": y & ~in_att}

    e = pl.read_parquet(R / f"exp_ensemble/{name}_metis64_R20/scores_test.parquet", columns=["t", "src", PRIMARY, f"{PRIMARY}_p"])
    if len(e) != test.height or not ((e["t"] == test["t"]) & (e["src"] == test["src"])).all():
        raise ValueError(f"{name}: scores do not align with the test rows")
    v2 = np.nan_to_num(e[PRIMARY].to_numpy(), nan=0.0, posinf=1e300)
    pv = np.clip(np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy(), nan=1.0), 1e-300, 1.0)
    s = pl.read_parquet(R / f"v3/struct/{name}_metis.parquet", columns=["a", "day", "p_struct"])
    t = (test.select("rid", "src", "dst", "day")
         .join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    ps = np.clip(np.minimum(1.0, 2 * np.minimum(t["p1"].fill_null(1.0).to_numpy(), t["p2"].fill_null(1.0).to_numpy())), 1e-300, 1.0)
    v3 = -np.log(pv) - np.log(ps)

    k = int(round(0.01 * len(y)))
    out = {"dataset": name, "pos": int(y.sum())}
    for label, score in (("v2", v2), ("v3", v3)):
        top = np.zeros(len(y), dtype=bool)
        top[np.argsort(-score, kind="stable")[:k]] = True
        out[label] = {m: float(top[masks[m]].mean()) if masks[m].any() else None for m in STRATA}
        out[label]["all"] = float(top[y].mean())
    out["share"] = {m: float(masks[m].sum() / y.sum()) for m in STRATA}
    return out


def main() -> None:
    rows = [diagnose(n) for n in (sys.argv[1:] or DEFAULT)]
    out = R / "v3" / "exploratory"
    out.mkdir(parents=True, exist_ok=True)
    (out / "diag_tempo.json").write_text(json.dumps(rows, indent=1))
    print("%-13s %6s | share %-23s | v2 recall@1%% %-29s | v3 recall@1%% %-29s" % ("dataset", "pos", " ".join(STRATA), " ".join(STRATA) + " all", " ".join(STRATA) + " all"))
    f = lambda x: "  n/a" if x is None else "%.3f" % x
    for r in rows:
        print("%-13s %6d | %s | %s | %s" % (r["dataset"], r["pos"], " ".join(f(r["share"][m]) for m in STRATA),
                                            " ".join(f(r["v2"][m]) for m in STRATA + ("all",)), " ".join(f(r["v3"][m]) for m in STRATA + ("all",))))


if __name__ == "__main__":
    main()
