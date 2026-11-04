"""The fusions of E10 on the test periods of the datasets that still have scores, next to the detector. Exploratory: these periods
have been seen. Large and the slowed datasets have no test scores on the laptop; Large is shown on validation by n_gate.py.

Usage (from the repository root): bash scripts/run.sh scripts/v4/fusion_test.py
Output: results/v4/fusion_test.json and a table on stdout.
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
TX = ["HI-Small", "LI-Small", "HI-Medium", "LI-Medium", "SAML-D", "TransXion", "Tide-HI", "Tide-LI", "PaySim"]
ACCOUNT = {"ETH-Phishing": "eth_phishing_account_labels", "Elliptic": "elliptic_account_labels"}
METHODS = ["v2", "v3", "tier_1000", "rrf_v2_v3", "rrf_core", "rrf_fans", "rrf_all"]
COLS = ["t", "src", "chain", "s_choice", "fan_in", "fan_out", "s_local_novel", "midas_r"]


def channels(name: str) -> tuple[pl.DataFrame, dict[str, np.ndarray]]:
    e = pl.read_parquet(R / f"exp_ensemble/{name}_metis64_R20/scores_test.parquet", columns=["t", "src", "dst", "label", PRIMARY, f"{PRIMARY}_p"])
    s = pl.read_parquet(R / f"v3/struct/{name}_metis.parquet", columns=["a", "day", "p_struct"])
    x = e.select("src", "dst", (pl.col("t") // e10.DAY).cast(pl.Int32).alias("day")).with_row_index("rid")
    j = (x.join(s.rename({"a": "src", "p_struct": "p1"}), on=["src", "day"], how="left")
         .join(s.rename({"a": "dst", "p_struct": "p2"}), on=["dst", "day"], how="left").sort("rid"))
    p2 = np.clip(np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0), 1e-300, 1.0)
    ps = np.clip(np.minimum(1.0, 2 * np.minimum(j["p1"].fill_null(1.0).to_numpy(), j["p2"].fill_null(1.0).to_numpy())), 1e-300, 1.0)
    ch = {"v2": np.nan_to_num(e[PRIMARY].to_numpy().astype(np.float64), nan=0.0, posinf=1e300), "struct": -np.log(ps), "v3": -np.log(p2) - np.log(ps)}
    n = pl.scan_parquet(R / f"exp_nested/{name}_metis64_w48/scores.parquet").select(COLS).filter((pl.col("t") >= e["t"].min()) & (pl.col("t") <= e["t"].max())).collect()
    if n.height != e.height or not ((n["t"] == e["t"]) & (n["src"] == e["src"])).all():
        raise ValueError(f"{name}: the rows of exp_nested do not align")
    for c in COLS[2:]:
        ch[c] = np.nan_to_num(n[c].fill_null(0).to_numpy().astype(np.float64), nan=0.0, posinf=1e300)
    return e.select("src", "dst", "label"), ch


def account_metrics(e: pl.DataFrame, score: np.ndarray, labels: pl.DataFrame) -> dict:
    """An account takes the maximum score of its transactions, as sender or receiver."""
    x = e.select("src", "dst").with_columns(pl.Series("s", score))
    a = pl.concat([x.select(pl.col("src").alias("a"), "s"), x.select(pl.col("dst").alias("a"), "s")]).group_by("a").agg(pl.col("s").max())
    a = a.join(labels, on="a", how="left").with_columns(pl.col("label").fill_null(0))
    return e10.metrics(a["label"].to_numpy().astype(np.int8), a["s"].to_numpy()) | {"rate": float(a["label"].mean())}


def main() -> None:
    res: dict = {}
    for name in [*TX, *ACCOUNT]:
        try:
            e, ch = channels(name)
        except Exception as ex:  # a dataset without one of the files is reported, not guessed
            print(f"-- {name}: {type(ex).__name__}: {str(ex)[:100]}")
            continue
        rk = {c: e10.ranks(v) for c, v in ch.items()}
        row: dict = {}
        labels = None
        if name in ACCOUNT:
            f = Path("data/processed") / f"{ACCOUNT[name]}.parquet"
            labels = pl.read_parquet(f)
            labels = labels.select(pl.col("id").cast(e["src"].dtype).alias("a"), pl.col("label").cast(pl.Int8)).unique("a")
        for m in METHODS:
            s = e10.combine(m, ch, rk)
            if s is None:
                continue
            if labels is None:
                y = e["label"].to_numpy().astype(np.int8)
                row[m] = e10.metrics(y, s) | {"rate": float(y.mean())}
            else:
                row[m] = account_metrics(e, s, labels)
        res[name] = row
        print(name, {m: round(v["auprc"] / v["rate"], 1) for m, v in row.items()}, flush=True)
    out = R / "v4/fusion_test.json"
    out.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
