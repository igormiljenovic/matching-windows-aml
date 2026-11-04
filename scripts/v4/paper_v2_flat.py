"""Plan step 1.3: frozen v2 with the nested null against frozen v2 with the flat null, on the test periods of the new datasets.

The frozen evaluation of v3 compared v3 with v3 flat, not v2 with v2 flat. Exploratory, and it changes no frozen result. Paired
cluster bootstrap with sender clusters and 200 replicates, as in the protocol of the paper; the scores do not keep the attempt.

Usage (from the repository root): bash scripts/run.sh scripts/v4/paper_v2_flat.py
Output: results/v4/paper/v2_flat.json (finished datasets are kept, so the script can be restarted)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl

from nna.eval.bootstrap import paired_bootstrap

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
NEW = [f"HI-Large-s{k}" for k in range(1, 7)] + [f"LI-Large-s{k}" for k in range(1, 7)] + ["AMLGentex-100k-s0", "AMLGentex-100k-s1"]
OUT = R / "v4/paper/v2_flat.json"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    for name in NEW:
        if name in res:
            continue
        a = pl.read_parquet(R / f"exp_ensemble/{name}_metis64_R20/scores_test.parquet", columns=["t", "src", "label", PRIMARY])
        b = pl.read_parquet(R / f"exp_ensemble/{name}_flat_R20/scores_test.parquet", columns=["t", "src", PRIMARY])
        if a.height != b.height or not ((a["t"] == b["t"]) & (a["src"] == b["src"])).all():
            raise ValueError(f"{name}: the rows of the two runs differ")
        clean = lambda c: np.nan_to_num(c.to_numpy().astype(np.float64), nan=0.0, posinf=1e300)
        bs = paired_bootstrap(a["label"].to_numpy(), {"v2": clean(a[PRIMARY]), "v2_flat": clean(b[PRIMARY])}, a["src"].to_numpy(), n_boot=200)
        res[name] = {"v2": bs["methods"]["v2"], "v2_flat": bs["methods"]["v2_flat"], "diff": bs["diffs"]["v2 - v2_flat"]}
        OUT.write_text(json.dumps(res, indent=1))
        d = res[name]
        print(name, round(d["v2"]["auprc"], 5), round(d["v2_flat"]["auprc"], 5), [round(x, 5) for x in d["diff"]["ci"]], flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
