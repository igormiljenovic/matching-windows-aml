"""E3, an exploratory addition written after the fixed rule was read: the same rows under the whole split and under the segments.

The rule compares the whole test period (days 67-95) with the mean lift of s5 and s6, whose test periods cover only days
75-79 and 91-95. Lift differs a lot between periods (4.8-23.3 on the HI-Large segments), so that comparison mixes the effect
of the cut with the effect of the period. Here the scores of the whole split are restricted to exactly the test rows of those
two segments. The outcome of the rule does not change. Also reported: lift per test day and alarms at BH q = 0.1 on the whole
split (K3 of docs/PREREGISTRATION.md).

Usage (from the repository root): bash scripts/run.sh scripts/v4/e3_paired.py
Where the scores exist (the server) it writes results/v4/e3/paired.json. Where the v3 results exist (the laptop) it also reads
results/v4/server/e3/paired.json and prints the comparison.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from nna.eval.protocol import DAY
from nna.scoring.combine import bh

R = Path("results")
PRIMARY = "dbl_fisher_wo_fans"
SPLITS = ("HI-Large", "LI-Large")
WINDOWS = {"s5": (75, 80), "s6": (91, 96)}  # test period of a segment: days 11-15 of a block that starts at 16 * (k - 1)
_spec = importlib.util.spec_from_file_location("e3_report", Path(__file__).with_name("e3_report.py"))
e3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e3)


def compute(split: str) -> dict | None:
    f = R / f"exp_ensemble/{split}-full_metis64_R20/scores_test.parquet"
    if not f.exists():
        return None
    e = pl.read_parquet(f, columns=["t", "label", PRIMARY, f"{PRIMARY}_p"])
    day = (e["t"] // DAY).to_numpy()
    y = e["label"].to_numpy()
    s = np.nan_to_num(e[PRIMARY].to_numpy().astype(np.float64), nan=0.0, posinf=1e300)
    out: dict = {"n": e.height, "positives": int(y.sum()), "windows": {}, "daily": []}
    covered = np.zeros(len(y), dtype=bool)
    for name, (a, b) in WINDOWS.items():
        m = (day >= a) & (day < b)
        covered |= m
        out["windows"][name] = {"n": int(m.sum()), "positives": int(y[m].sum()), **e3.metrics(y[m], s[m])}
    out["windows"]["other_days"] = {"n": int((~covered).sum()), "positives": int(y[~covered].sum()), **e3.metrics(y[~covered], s[~covered])}
    for d in np.unique(day):
        m = day == d
        if y[m].sum() > 0:
            out["daily"].append({"day": int(d), "n": int(m.sum()), "positives": int(y[m].sum()), "lift": float(average_precision_score(y[m], s[m]) / y[m].mean())})
    p = np.clip(np.nan_to_num(e[f"{PRIMARY}_p"].to_numpy().astype(np.float64), nan=1.0), 1e-300, 1.0)
    alerts = bh(p, 0.1)
    out["bh_q0.1"] = {"alerts": int(alerts.sum()), "true": int(y[alerts].sum())}
    return out


def compare(res: dict) -> dict:
    """Against the frozen evaluation of the segments."""
    table = {}
    for split in SPLITS:
        if split not in res or not (R / f"v3/eval/{split}-s5.json").exists():
            continue
        rows = {}
        for w in WINDOWS:
            seg = json.loads((R / f"v3/eval/{split}-{w}.json").read_text())
            who, m = res[split]["windows"][w], seg["tx"]["v2"]
            rows[w] = {"same_rows": who["n"] == seg["n"] and who["positives"] == seg["positives"], "n": [who["n"], seg["n"]], "positives": [who["positives"], seg["positives"]],
                       "lift_whole": who["lift"], "lift_segment": m["auprc"] / (seg["positives"] / seg["n"]), "r@1%": [who["r@1%"], m["r@1%"]], "p@100": [who["p@100"], m["p@100"]], "p@1000": [who["p@1000"], m["p@1000"]],
                       "bh_segment": seg["bh_q0.1"]["v2"]}
        a, b = np.mean([r["lift_whole"] for r in rows.values()]), np.mean([r["lift_segment"] for r in rows.values()])
        table[split] = {"windows": rows, "mean_lift_whole": float(a), "mean_lift_segment": float(b), "ratio": float(a / b)}
    return table


def main() -> None:
    res = {s: r for s in SPLITS if (r := compute(s)) is not None}
    if res:
        out = R / "v4" / "e3"
        out.mkdir(parents=True, exist_ok=True)
        (out / "paired.json").write_text(json.dumps(res, indent=1))
    else:
        res = json.loads((R / "v4/server/e3/paired.json").read_text())
    print(json.dumps({"bh": {k: v["bh_q0.1"] for k, v in res.items()}, "windows": {k: v["windows"] for k, v in res.items()}, "compare": compare(res)}, indent=1))


if __name__ == "__main__":
    main()
