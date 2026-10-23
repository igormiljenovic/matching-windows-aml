"""Descriptive statistics of the benchmark datasets (Table I of the paper)."""
import json
from pathlib import Path

import polars as pl

from nna.data import registry

out = {}
for name in registry.DATASETS:
    df, spec = registry.load(name)
    df = df.filter(pl.col("src") != pl.col("dst"))
    p = registry.periods_for(df)
    n_acc = pl.concat([df["src"], df["dst"]]).n_unique()
    if spec.label_level == "account":
        lab = registry.account_labels(name)
        pos, rate = int(lab["label"].sum()), float(lab["label"].sum() / n_acc)
    else:
        pos, rate = int(df["label"].sum()), float(df["label"].mean())
    out[name] = {"tx": df.height, "accounts": n_acc, "days": p.test_end, "positives": pos, "rate": rate,
                 "level": spec.label_level, "periods": [p.burn_in_end, p.val_end, p.test_end]}
    print(name, out[name], flush=True)
Path(__file__).with_name("dataset_stats.json").write_text(json.dumps(out, indent=2))
