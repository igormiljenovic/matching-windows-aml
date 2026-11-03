"""E11, round 2 (docs/PLAN_v4.md): v2 and rrf_core with a longer window, on the validation period of one dataset.

rrf_core is the reciprocal rank fusion of E10 over v2, struct, chain and s_choice, where v2 and chain use the longer window and
the structural part keeps its own 48 h. v2multi is the same fusion over v2 at two windows. The pilot showed that 96 h is the
better window at the normal tempo and 288 h at the slow one, and this asks whether one list can have both. The rows must be
the same as those of the run at 48 h. A window that has not been computed is skipped.

Usage (from the repository root): bash scripts/run.sh scripts/v4/e11_rows.py DATASET W [W ...]
Output: results/v4/e11/rows_<dataset>.json
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
PAIRS = [(96, 288), (96, 672)]
_spec = importlib.util.spec_from_file_location("e10_fusion", Path(__file__).with_name("e10_fusion.py"))
e10 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e10)


def main(name: str, windows: list[int]) -> None:
    y, ch, _ = e10.load(name)
    base = pl.read_parquet(e10.locate(name)[0], columns=["t", "src"])
    struct_rank = e10.ranks(ch["struct"])
    del ch
    row: dict = {"rate": float(y.mean()), "positives": int(y.sum()), "methods": {}}
    v2_rank: dict[int, np.ndarray] = {}
    for w in windows:
        f = R / f"exp_ensemble/{name}_metis64_R20_w{w}/scores_val.parquet"
        if not f.exists():
            print(f"-- {name} w{w}: not available")
            continue
        e = pl.read_parquet(f, columns=["t", "src", "label", PRIMARY, f"{PRIMARY}_p"])
        if e.height != base.height or not ((e["t"] == base["t"]) & (e["src"] == base["src"])).all() or not (e["label"].to_numpy() == y).all():
            raise ValueError(f"{name} w{w}: the rows differ from those of 48 h")
        v2 = np.nan_to_num(e[PRIMARY].to_numpy().astype(np.float64), nan=0.0, posinf=1e300)
        p = np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0)
        row["methods"][f"v2_w{w}"] = e10.metrics(y, v2) | {"share_p_le_1e3_unlabelled": float((p[y == 0] <= 1e-3).mean())}
        v2_rank[w] = e10.ranks(v2)
        f = R / f"exp_nested/{name}_metis64_w{w}/scores.parquet"
        if f.exists():
            n = pl.read_parquet(f, columns=["t", "src", "chain", "s_choice"]).filter((pl.col("t") >= e["t"].min()) & (pl.col("t") <= e["t"].max()))
            if n.height != e.height or not ((n["t"] == e["t"]) & (n["src"] == e["src"])).all():
                raise ValueError(f"{name} w{w}: the rows of exp_nested do not align")
            ranks = [v2_rank[w], struct_rank] + [e10.ranks(np.nan_to_num(n[c].fill_null(0).to_numpy().astype(np.float64), nan=0.0, posinf=1e300)) for c in ("chain", "s_choice")]
            row["methods"][f"rrf_core_w{w}"] = e10.metrics(y, sum(1.0 / (e10.C + r) for r in ranks))
    for a, b in PAIRS:
        if a in v2_rank and b in v2_rank:
            row["methods"][f"v2multi_{a}_{b}"] = e10.metrics(y, 1.0 / (e10.C + v2_rank[a]) + 1.0 / (e10.C + v2_rank[b]))
    out = R / "v4" / "e11"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"rows_{name}.json").write_text(json.dumps({"rows": {name: row}}, indent=1))
    print(json.dumps({name: {k: {m: round(x, 4) for m, x in v.items()} for k, v in row["methods"].items()}}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], [int(x) for x in sys.argv[2:]])
