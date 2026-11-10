"""Tables of the paper, generated from the result files so that no number in a table is copied by hand.

table_tide.tex     the pre-registered test on fresh Tide data (results/v4/tide_fresh/report.json)
table_results.tex  the fused ranking and its parts on all other datasets, test periods (results/v4/mix/*.json),
                   with the best baseline from docs/final_criteria_v2.json where all three baselines were run
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIX = ROOT / "results/v4/mix"
BASE = {"midas_r": "M", "flowscope_b10": "F", "flowscope_b50": "F", "iforest": "I"}
# (file stem or list of stems, name in the paper); None: \midrule
ROWS = [
    ("HI-Small", "IBM HI-Small"), ("LI-Small", "IBM LI-Small"), ("HI-Medium", "IBM HI-Medium"), ("LI-Medium", "IBM LI-Medium"),
    ("HI-Small-f6", "IBM HI-Small, slowed"), ("LI-Small-f6", "IBM LI-Small, slowed"),
    ("SAML-D", "SAML-D"), ("TransXion", "TransXion"), ("Tide-HI", "Tide-HI"), ("Tide-LI", "Tide-LI"), None,
    (["AMLGentex-e1-10k-s0", "AMLGentex-e1-10k-s1", "AMLGentex-e1-10k-s2",
      "AMLGentex-e1-10k-s0-shuf", "AMLGentex-e1-10k-s1-shuf", "AMLGentex-e1-10k-s2-shuf"], "AMLGentex 10k"),
    (["AMLGentex-100k-s0-shuf", "AMLGentex-100k-s1-shuf"], "AMLGentex 100k"),
    ("PaySim", "PaySim"), ("ETH-Phishing", "ETH phishing$^\\ast$"), ("Elliptic", "Elliptic$^\\ast$"),
]


def lift(x: float) -> str:
    return f"{x:.1f}" if x < 10 else f"{x:.0f}"


def span(xs: list[float]) -> str:
    a, b = lift(min(xs)), lift(max(xs))
    return a if a == b else f"{a}--{b}"


def signed(x: float) -> str:
    return ("+" if x >= 0 else "$-$") + (f"{abs(x):.3f}" if abs(x) >= 0.0095 else f"{abs(x):.4f}")


def ci(lo: float, hi: float) -> str:
    s = rf"\ci{{{signed(lo)}}}{{{signed(hi)}}}"
    return rf"\textbf{{{s}}}" if lo > 0 or hi < 0 else s


def results_table() -> None:
    crit = {d["dataset"]: d for d in json.loads((ROOT / "docs/final_criteria_v2.json").read_text())["datasets"]}
    lines = []
    for row in ROWS:
        if row is None:
            lines.append(r"\midrule")
            continue
        stems, name = row
        stems = stems if isinstance(stems, list) else [stems]
        tests = [json.loads((MIX / f"{s}.json").read_text())["test"] for s in stems]
        L = lambda m: [t["methods"][m]["auprc"] / t["rate"] for t in tests]  # noqa: E731
        P = lambda m: [t["methods"][m]["p@100"] for t in tests]  # noqa: E731
        rate = [t["rate"] * 100 for t in tests]
        chance = f"{rate[0]:.2f}" if len(rate) == 1 else f"{min(rate):.2f}--{max(rate):.2f}"
        mix = span(L("mix"))
        if len(stems) == 1 and "ci_mix_minus_v2_senders" in tests[0]:
            d = ci(*tests[0]["ci_mix_minus_v2_senders"])
        elif len(stems) > 1:
            below = sum(t["ci_mix_minus_v2_senders"][1] < 0 for t in tests)
            d = f"below 0 on {below} of {len(stems)}"
        else:
            d = "--"
        if len(stems) == 1 and stems[0] in crit:
            c = crit[stems[0]]
            b = c["best_baseline"]
            base = f"{lift(c['auprc'][b] / (c['positives'] / c['n']))} ({BASE[b]})"
        else:
            base = f"{span(L('midas'))} (M$^\\dagger$)"
        p = lambda m: f"{min(P(m)):.2f}" if min(P(m)) == max(P(m)) else f"{min(P(m)):.2f}--{max(P(m)):.2f}"  # noqa: E731
        lines.append(" & ".join([name, chance, span(L("v2")), span(L("w288")), span(L("v3")), mix, d, p("v2"), p("mix"), base]) + r" \\")
    out = Path(__file__).with_name("table_results.tex")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


TIDE = [("Tide-HI-s201", "HI"), ("Tide-HI-slow-s201", "HI, slowed"), ("Tide-LI-s201", "LI"), ("Tide-LI-slow-s201", "LI, slowed")]


def tide_table() -> None:
    r = json.loads((ROOT / "results/v4/tide_fresh/report.json").read_text())
    lines = []
    for key, name in TIDE:
        d = r[key]; m = d["methods"]; rate = d["rate"]
        lines.append(" & ".join([name, f"{100 * d['hops_within_48h']:.0f}", f"{100 * rate:.2f}",
                                 lift(m["48h"]["auprc"] / rate), lift(m["288h"]["auprc"] / rate), lift(m["mix"]["auprc"] / rate),
                                 ci(*d["ci_288_minus_48"]), ci(*d["ci_mix_minus_48"])]) + r" \\")
    out = Path(__file__).with_name("table_tide.tex")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    results_table()
    tide_table()
