"""Stage 4 comparators on datasets whose labels have already been inspected, validation and test. Exploratory: it serves to
find errors in the new code and to describe the comparators before the protocol is fixed; it is not evidence.

Methods: the detector at 48 h (v2) and 288 h (w288), the fused ranking of the paper (mix), a plain rank fusion of the two
windows (rrf_48_288), and the amount-and-time matching baseline at both windows and its rank fusion over the windows.

Usage (from the repository root): bash scripts/run.sh scripts/v4/stage4_seen.py DATASET [DATASET ...]
Needs results/v4/stage4/match/<dataset>.parquet (scripts/v4/stage4_match.py).
Output: results/v4/stage4/seen/<dataset>.json and a table of lifts on stdout.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

R = Path("results")
HERE = Path(__file__).parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mx = _load("mix_eval")
METHODS = {
    "v2": ["v2"], "w288": ["w288"], "mix": ["v2", "w288", "v3", "s_choice", "chain"], "rrf_48_288": ["v2", "w288"],
    "match_w48": ["match_w48"], "match_w288": ["match_w288"], "match_m_w48": ["match_m_w48"], "match_m_w288": ["match_m_w288"],
    "rrf_match": ["match_w48", "match_w288"],
}


def add_match(name: str, rows_t: np.ndarray, rows_src: np.ndarray, ch: dict) -> None:
    m = pl.read_parquet(R / f"v4/stage4/match/{name}.parquet").filter(
        (pl.col("t") >= int(rows_t.min())) & (pl.col("t") <= int(rows_t.max())))
    if m.height != len(rows_t) or not ((m["t"].to_numpy() == rows_t) & (m["src"].to_numpy() == rows_src)).all():
        raise ValueError(f"{name}: the rows of the matching baseline do not align")
    for c in ("match_w48", "match_m_w48", "match_w288", "match_m_w288"):
        ch[c] = m[c].to_numpy().astype(np.float64)


def main(names: list[str]) -> None:
    out = R / "v4/stage4/seen"
    out.mkdir(parents=True, exist_ok=True)
    for name in names:
        res: dict = {}
        for split in ("val", "test"):
            f_val = mx.e10.locate(name)[0]
            e = pl.read_parquet(f_val.with_name(f"scores_{split}.parquet"), columns=["t", "src"])
            rows, ch = mx.channels(name, split)
            add_match(name, e["t"].to_numpy(), e["src"].to_numpy(), ch)
            y = rows["label"].to_numpy().astype(np.int8)
            rk = {c: mx.e10.ranks(v) for c, v in ch.items()}
            res[split] = {"rate": float(y.mean()), "positives": int(y.sum()), "methods": {}}
            for m, parts in METHODS.items():
                if all(p in ch for p in parts):
                    s = ch[parts[0]] if len(parts) == 1 else sum(1.0 / (mx.e10.C + rk[p]) for p in parts)
                    res[split]["methods"][m] = mx.e10.metrics(y, s)
            print(name, split, {m: round(v["auprc"] / res[split]["rate"], 1) for m, v in res[split]["methods"].items()}, flush=True)
        (out / f"{name}.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
