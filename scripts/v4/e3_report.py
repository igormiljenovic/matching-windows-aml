"""E3 and E9 report (docs/PLAN_v4.md).

E3 reads whole Large splits against the v3 segments whose test periods overlap with the test period of the whole split
(s5 and s6). The rule fixed before the run: a lift at least twice the mean of those segments means that cutting into
blocks is an important cause of the drop; otherwise it is not. The compressed split (attempts sped up six times, the
inverse of E2) answers whether tempo alone brings the Medium level back.
E9 compares the reruns of HI-Small on two machines. Claims of reproducibility in the paper depend on it.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e3_report.py
Output: results/v4/e3/report.json and a table on stdout.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from nna.eval.protocol import DAY

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
FAST = 48 * 60


def metrics(y: np.ndarray, s: np.ndarray) -> dict:
    s = np.nan_to_num(np.asarray(s, dtype=np.float64), nan=0.0, posinf=1e300)
    order = np.lexsort((np.arange(len(s)), -s))
    k = max(1, int(round(0.01 * len(y))))
    ap = float(average_precision_score(y, s))
    return {"auprc": ap, "lift": ap / float(y.mean()), "r@1%": float(y[order[:k]].sum() / y.sum()), "p@100": float(y[order[:100]].mean()), "p@1000": float(y[order[:1000]].mean())}


def v3_score(e: pl.DataFrame, struct_file: Path) -> np.ndarray | None:
    if not struct_file.exists():
        return None
    s = pl.read_parquet(struct_file, columns=["a", "day", "p_struct"])
    x = e.select("src", "dst", (pl.col("t") // DAY).cast(pl.Int32).alias("day")).with_row_index("rid")
    t = (x.join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    p2 = np.clip(np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0), 1e-300, 1.0)
    ps = np.clip(np.minimum(1.0, 2 * np.minimum(t["p1"].fill_null(1.0).to_numpy(), t["p2"].fill_null(1.0).to_numpy())), 1e-300, 1.0)
    return -np.log(p2) - np.log(ps)


def whole(name: str) -> dict | None:
    f = R / f"exp_ensemble/{name}_metis64_R20/scores_test.parquet"
    if not f.exists():
        return None
    e = pl.read_parquet(f, columns=["t", "src", "dst", "label", PRIMARY, f"{PRIMARY}_p"])
    y = e["label"].to_numpy()
    out = {"dataset": name, "rows": e.height, "positives": int(y.sum()), "rate": float(y.mean()), "days": [int(e["t"].min() // DAY), int(e["t"].max() // DAY)],
           "v2": metrics(y, e[PRIMARY].to_numpy())}
    v3 = v3_score(e, R / f"v4/e3/struct/{name}_metis.parquet")
    if v3 is not None:
        out["v3"] = metrics(y, v3)
    k = max(1, int(round(0.01 * e.height)))
    q = e[f"{PRIMARY}_p"].fill_null(1.0).fill_nan(1.0).to_numpy()[y == 0]
    out["share_p_le_1e3"] = float(np.mean(q <= 1e-3))
    out["k"] = k
    return out


def segments(split: str) -> dict:
    rows = [json.loads((R / f"v3/eval/{split}-s{k}.json").read_text()) for k in (5, 6)] if (R / f"v3/eval/{split}-s5.json").exists() else []
    return {"lift_v2_mean_s5_s6": float(np.mean([r["tx"]["v2"]["auprc"] / (r["positives"] / r["n"]) for r in rows]))} if rows else {}


def machines() -> dict | None:
    a = R / "v4/e9/laptop_HI-Small.parquet"
    b = R / "exp_ensemble/HI-Small_metis64_R20_e9/scores_test.parquet"
    if not (a.exists() and b.exists()):
        return None
    x = pl.read_parquet(a, columns=["t", "src", "dst", PRIMARY, f"{PRIMARY}_p"])
    y = pl.read_parquet(b, columns=["t", "src", "dst", PRIMARY, f"{PRIMARY}_p"])
    same_rows = x.height == y.height and all(x[c].equals(y[c]) for c in ("t", "src", "dst"))
    sa, sb = x[PRIMARY].fill_null(0).fill_nan(0).to_numpy(), y[PRIMARY].fill_null(0).fill_nan(0).to_numpy()
    return {"same_rows": same_rows, "identical_share": float(np.mean(sa == sb)) if same_rows else None, "max_abs_diff": float(np.max(np.abs(sa - sb))) if same_rows else None}


def main() -> None:
    rep = {"whole": [r for r in (whole(n) for n in ("HI-Large-full", "LI-Large-full", "HI-Large-full-f0p1667", "LI-Large-full-f0p1667")) if r],
           "segments": {s: segments(s) for s in ("HI-Large", "LI-Large")}, "e9_machines": machines()}
    out = R / "v4" / "e3"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
