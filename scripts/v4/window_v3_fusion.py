"""Exploratory: v2 with a longer window fused with v3. Does the long window add to v3, or v3 to the long window?

v3 at 48 h is the frozen one; v3_wW is the Fisher combination of the p-value of v2 at window W with the structural p-value, which keeps its 48 h.
Only datasets whose scores are on the laptop: Medium and Large have none at longer windows.

Usage (from the repository root): bash scripts/run.sh scripts/v4/window_v3_fusion.py
Output: results/v4/window_v3_fusion.json and a table on stdout.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import polars as pl

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
_spec = importlib.util.spec_from_file_location("e10_fusion", Path(__file__).with_name("e10_fusion.py"))
e10 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e10)
SETS = ["HI-Small", "LI-Small", "SAML-D", "TransXion", "Tide-HI", "Tide-LI"]
SLOW = ["HI-Small-f6", "LI-Small-f6"]
WINDOWS = [96, 288, 672]


def struct_p(name: str, e: pl.DataFrame) -> np.ndarray:
    folder = "v4/e2/struct" if name in SLOW else "v3/struct"
    s = pl.read_parquet(R / f"{folder}/{name}_metis.parquet", columns=["a", "day", "p_struct"])
    x = e.select("src", "dst", (pl.col("t") // e10.DAY).cast(pl.Int32).alias("day")).with_row_index("rid")
    j = (x.join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    return np.clip(np.minimum(1.0, 2 * np.minimum(j["p1"].fill_null(1.0).to_numpy(), j["p2"].fill_null(1.0).to_numpy())), 1e-300, 1.0)


def score(e: pl.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    return (np.nan_to_num(e[PRIMARY].to_numpy().astype(np.float64), nan=0.0, posinf=1e300),
            np.clip(np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0), 1e-300, 1.0))


def rrf(*scores: np.ndarray) -> np.ndarray:
    return sum(1.0 / (e10.C + e10.ranks(s)) for s in scores)


def one(name: str, split: str) -> dict | None:
    base = "" if name in SLOW else "_e0"
    f = R / f"exp_ensemble/{name}_metis64_R20{base}/scores_{split}.parquet"
    if not f.exists():
        f = R / f"exp_ensemble/{name}_metis64_R20/scores_{split}.parquet"
    if not f.exists():
        return None
    cols = ["t", "src", "dst", "label", PRIMARY, f"{PRIMARY}_p"]
    e = pl.read_parquet(f, columns=cols)
    y = e["label"].to_numpy().astype(np.int8)
    ps = struct_p(name, e)
    v2, p2 = score(e)
    v3 = -np.log(p2) - np.log(ps)
    out = {"rate": float(y.mean()), "v2": e10.metrics(y, v2), "v3": e10.metrics(y, v3), "v2+v3": e10.metrics(y, rrf(v2, v3))}
    for w in WINDOWS:
        g = R / f"exp_ensemble/{name}_metis64_R20_w{w}/scores_{split}.parquet"
        if not g.exists():
            continue
        a = pl.read_parquet(g, columns=["t", "src", PRIMARY, f"{PRIMARY}_p"])
        if a.height != e.height or not ((a["t"] == e["t"]) & (a["src"] == e["src"])).all():
            raise ValueError(f"{name} w{w} {split}: rows do not align")
        vw, pw = score(a)
        v3w = -np.log(pw) - np.log(ps)
        out[f"v2_w{w}"] = e10.metrics(y, vw)
        out[f"v2_w{w}+v3"] = e10.metrics(y, rrf(vw, v3))
        out[f"v3_w{w}"] = e10.metrics(y, v3w)
        out[f"v2_w{w}+v3_w{w}"] = e10.metrics(y, rrf(vw, v3w))
    return out


def main() -> None:
    res: dict = {}
    for split in ("val", "test"):
        res[split] = {}
        for name in [*SETS, *SLOW]:
            r = one(name, split)
            if r is None:
                print(f"-- {name} {split}: no scores")
                continue
            res[split][name] = r
            print(split, name, {k: round(v["auprc"] / r["rate"], 1) for k, v in r.items() if k != "rate"}, flush=True)
    (R / "v4/window_v3_fusion.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
