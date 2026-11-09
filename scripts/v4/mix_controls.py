"""The mix fixed in docs/PREREGISTRATION_TIDE.md on the control datasets, test period only (their base runs kept no validation scores). Exploratory.

Elliptic and ETH-Phishing have labels on accounts: an account takes the maximum score of its transactions, as sender or receiver.
The others have labels on transactions. An interval for mix minus detector is given only for the latter (200 replicates over senders).

Usage (from the repository root): bash scripts/run.sh scripts/v4/mix_controls.py DATASET [DATASET ...]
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


ft = _load("fusion_test")
mx = _load("mix_eval")
e10 = mx.e10


def main(names: list[str]) -> None:
    out = R / "v4/mix"
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261104)
    for name in names:
        rows, ch = ft.channels(name)
        a = pl.read_parquet(R / f"exp_ensemble/{name}_metis64_R20_w288/scores_test.parquet", columns=["src", "dst", PRIMARY])
        if a.height != rows.height or not ((a["src"] == rows["src"]) & (a["dst"] == rows["dst"])).all():
            raise ValueError(f"{name}: the rows of the 288 h run do not align")
        ch["w288"] = mx.clean(a[PRIMARY])
        rk = {c: e10.ranks(v) for c, v in ch.items()}
        score = {m: (ch[p[0]] if len(p) == 1 else sum(1.0 / (e10.C + rk[c]) for c in p)) for m, p in mx.MIXES.items() if all(c in ch for c in p)}
        if name in ft.ACCOUNT:
            lab = pl.read_parquet(Path("data/processed") / f"{ft.ACCOUNT[name]}.parquet")
            lab = lab.select(pl.col("id").cast(rows["src"].dtype).alias("a"), pl.col("label").cast(pl.Int8)).unique("a")
            met = {m: ft.account_metrics(rows, s, lab) for m, s in score.items()}
            res = {"level": "account", "rate": met["mix"]["rate"], "methods": met}
        else:
            y = rows["label"].to_numpy().astype(np.int8)
            res = {"level": "transaction", "rate": float(y.mean()), "positives": int(y.sum()), "methods": {m: e10.metrics(y, s) for m, s in score.items()}}
            mx.ev.REPLICATES = mx.REPLICATES
            res["ci_mix_minus_v2_senders"] = mx.ev.difference(y, np.unique(rows["src"].to_numpy(), return_inverse=True)[1], score["mix"], score["v2"], rng)
        print(name, res["level"], {m: round(v["auprc"] / res["rate"], 2) for m, v in res["methods"].items()}, res.get("ci_mix_minus_v2_senders", ""), flush=True)
        (out / f"{name}.json").write_text(json.dumps({"test": res}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
