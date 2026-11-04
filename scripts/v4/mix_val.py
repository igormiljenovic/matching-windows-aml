"""Exploratory, validation periods only: mixes of the channels with short and long windows, to fix a small number of candidates before any test.

The idea of a mix: one ranked list per kind of evidence, each at the time scale where it is informative. Test periods are not read.

Usage (from the repository root): bash scripts/run.sh scripts/v4/mix_val.py [DATASET ...]
Output: results/v4/mix_val.json (merged with what is already there) and a table on stdout.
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
_spec = importlib.util.spec_from_file_location("e10_fusion", Path(__file__).with_name("e10_fusion.py"))
e10 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e10)
DEFAULT = ["HI-Small", "LI-Small", "SAML-D", "TransXion", "Tide-HI", "Tide-LI", "HI-Small-f6", "LI-Small-f6"]
MIXES = {
    "v2": ["v2"],
    "w96": ["w96"],
    "w288": ["w288"],
    "w672": ["w672"],
    "v2+v3": ["v2", "v3"],
    "w96+v3": ["w96", "v3"],
    "w288+v3": ["w288", "v3"],
    "core": ["v2", "struct", "chain", "s_choice"],
    "fans": ["v2", "struct", "chain", "s_choice", "fan_in", "fan_out"],
    "48+288+v3": ["v2", "w288", "v3"],
    "48+672+v3": ["v2", "w672", "v3"],
    "48+288+v3+choice": ["v2", "w288", "v3", "s_choice"],
    "48+672+v3+choice": ["v2", "w672", "v3", "s_choice"],
    "48+96+672+v3+choice": ["v2", "w96", "w672", "v3", "s_choice"],
    "48+288+choice": ["v2", "w288", "s_choice"],
    "48+288+v3+choice+chain": ["v2", "w288", "v3", "s_choice", "chain"],
    "48+288+v3+choice+fans": ["v2", "w288", "v3", "s_choice", "fan_in", "fan_out"],
    "96+v3+choice": ["w96", "v3", "s_choice"],
    "288+v3+choice": ["w288", "v3", "s_choice"],
}


def channels(name: str) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    y, ch, _ = e10.load(name)
    base = pl.read_parquet(e10.locate(name)[0], columns=["t", "src"])
    for w in (96, 288, 672):
        f = R / f"exp_ensemble/{name}_metis64_R20_w{w}/scores_val.parquet"
        if f.exists():
            e = pl.read_parquet(f, columns=["t", "src", PRIMARY])
            if e.height != base.height or not ((e["t"] == base["t"]) & (e["src"] == base["src"])).all():
                raise ValueError(f"{name} w{w}: rows differ")
            ch[f"w{w}"] = np.nan_to_num(e[PRIMARY].to_numpy().astype(np.float64), nan=0.0, posinf=1e300)
    return y, ch


def main() -> None:
    names = sys.argv[1:] or DEFAULT
    out_file = R / "v4/mix_val.json"
    res = json.loads(out_file.read_text()) if out_file.exists() else {}
    for name in names:
        y, ch = channels(name)
        rk = {c: e10.ranks(v) for c, v in ch.items()}
        row = {"rate": float(y.mean()), "methods": {}}
        for m, parts in MIXES.items():
            if all(p in rk for p in parts):
                s = ch[parts[0]] if len(parts) == 1 else sum(1.0 / (e10.C + rk[p]) for p in parts)
                row["methods"][m] = e10.metrics(y, s)
        res[name] = row
        out_file.write_text(json.dumps(res, indent=1))
        print(name, "done", flush=True)
    sets = list(res)
    print("\nlift on validation")
    print("%-24s" % "mix" + "".join("%9s" % s.replace("Small", "Sm").replace("-f6", "s")[:8] for s in sets) + "%8s" % "meanrel")
    best = {d: max(v["auprc"] for v in res[d]["methods"].values()) for d in sets}
    fam = {"IBM": ["HI-Small", "LI-Small"], "slow": ["HI-Small-f6", "LI-Small-f6"], "SAML": ["SAML-D"], "TX": ["TransXion"], "Tide": ["Tide-HI", "Tide-LI"]}
    fam = {k: [d for d in v if d in res] for k, v in fam.items()}
    fam = {k: v for k, v in fam.items() if v}
    score = {m: np.mean([np.mean([res[d]["methods"][m]["auprc"] / best[d] for d in ds]) for ds in fam.values()]) for m in MIXES if all(m in res[d]["methods"] for d in sets)}
    for m in sorted(score, key=lambda k: -score[k]):
        print("%-24s" % m + "".join("%9.1f" % (res[d]["methods"][m]["auprc"] / res[d]["rate"]) for d in sets) + "%8.3f" % score[m])


if __name__ == "__main__":
    main()
