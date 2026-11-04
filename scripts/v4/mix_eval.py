"""The mix fixed in docs/PREREGISTRATION_TIDE.md and its comparators on already inspected datasets, validation and test. Exploratory.

mix = rank fusion of the detector at 48 h and at 288 h, the extension at 48 h, the counterparty surprise and the chain score.

Usage (from the repository root): bash scripts/run.sh scripts/v4/mix_eval.py DATASET [DATASET ...]
Output: results/v4/mix/<dataset>.json and a table on stdout.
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
HERE = Path(__file__).parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


e10 = _load("e10_fusion")
ev = _load("tide_fresh_eval")
MIXES = {
    "v2": ["v2"], "w96": ["w96"], "w288": ["w288"], "v3": ["v3"], "v2+v3": ["v2", "v3"], "w96+v3": ["w96", "v3"], "w288+v3": ["w288", "v3"],
    "core": ["v2", "struct", "chain", "s_choice"], "fans": ["v2", "struct", "chain", "s_choice", "fan_in", "fan_out"],
    "mix": ["v2", "w288", "v3", "s_choice", "chain"], "mix+fans": ["v2", "w288", "v3", "s_choice", "fan_in", "fan_out"], "midas": ["midas_r"],
}
COLS = ["t", "src", "chain", "s_choice", "fan_in", "fan_out", "s_local_novel", "midas_r"]
REPLICATES = 200


def clean(x) -> np.ndarray:
    return np.nan_to_num(x.to_numpy().astype(np.float64), nan=0.0, posinf=1e300)


def channels(name: str, split: str) -> tuple[pl.DataFrame, dict[str, np.ndarray]]:
    f_val, f_struct, f_nested = e10.locate(name)
    e = pl.read_parquet(f_val.with_name(f"scores_{split}.parquet"), columns=["t", "src", "dst", "label", PRIMARY, f"{PRIMARY}_p"])
    s = pl.read_parquet(f_struct, columns=["a", "day", "p_struct"])
    x = e.select("src", "dst", (pl.col("t") // e10.DAY).cast(pl.Int32).alias("day")).with_row_index("rid")
    j = (x.join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    p2 = np.clip(np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0), 1e-300, 1.0)
    ps = np.clip(np.minimum(1.0, 2 * np.minimum(j["p1"].fill_null(1.0).to_numpy(), j["p2"].fill_null(1.0).to_numpy())), 1e-300, 1.0)
    ch = {"v2": clean(e[PRIMARY]), "struct": -np.log(ps), "v3": -np.log(p2) - np.log(ps)}
    n = pl.scan_parquet(f_nested).select(COLS).filter((pl.col("t") >= e["t"].min()) & (pl.col("t") <= e["t"].max())).collect()
    if n.height != e.height or not ((n["t"] == e["t"]) & (n["src"] == e["src"])).all():
        raise ValueError(f"{name} {split}: the rows of exp_nested do not align")
    for c in COLS[2:]:
        ch[c] = clean(n[c].fill_null(0))
    for w in (96, 288):
        g = R / f"exp_ensemble/{name}_metis64_R20_w{w}/scores_{split}.parquet"
        if g.exists():
            a = pl.read_parquet(g, columns=["t", "src", PRIMARY])
            if a.height != e.height or not ((a["t"] == e["t"]) & (a["src"] == e["src"])).all():
                raise ValueError(f"{name} w{w} {split}: rows do not align")
            ch[f"w{w}"] = clean(a[PRIMARY])
    return e.select("src", "label"), ch


def main(names: list[str]) -> None:
    out = R / "v4/mix"
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261104)
    for name in names:
        res: dict = {}
        for split in ("val", "test"):
            rows, ch = channels(name, split)
            y = rows["label"].to_numpy().astype(np.int8)
            rk = {c: e10.ranks(v) for c, v in ch.items()}
            score = {}
            for m, parts in MIXES.items():
                if all(p in ch for p in parts):
                    score[m] = ch[parts[0]] if len(parts) == 1 else sum(1.0 / (e10.C + rk[p]) for p in parts)
            res[split] = {"rate": float(y.mean()), "positives": int(y.sum()), "methods": {m: e10.metrics(y, s) for m, s in score.items()}}
            if split == "test" and "mix" in score:
                c = np.unique(rows["src"].to_numpy(), return_inverse=True)[1]
                ev.REPLICATES = REPLICATES
                res[split]["ci_mix_minus_v2_senders"] = ev.difference(y, c, score["mix"], score["v2"], rng)
            print(name, split, {m: round(v["auprc"] / res[split]["rate"], 1) for m, v in res[split]["methods"].items()}, res[split].get("ci_mix_minus_v2_senders", ""), flush=True)
        (out / f"{name}.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
