"""Tables of the paper, generated from the result files so that no number in a table is copied by hand.

table_tide.tex     the paired Tide test of stages 3 and 4 (results/v4/stage4/report.json, reanalysis_s201.json)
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
        lines.append(" & ".join([name, chance, span(L("v2")), span(L("w288")), mix, d, p("v2"), p("mix"), base]) + r" \\")
    out = Path(__file__).with_name("table_results.tex")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


# Pairs of the paired Tide test: stage 3 (seed 201; intervals from the documented reanalysis with 2000 replicates) and
# stage 4 (seeds 202-204). Lifts do not depend on the number of replicates.
PAIRS = [("HI", 201), ("LI", 201), ("HI", 202), ("LI", 202), ("HI", 203), ("LI", 203), ("HI", 204), ("LI", 204)]
S3 = ROOT / "results/v4/stage4/reanalysis_s201.json"
S4 = ROOT / "results/v4/stage4/report.json"


def pp(x: float) -> str:
    return ("" if x >= 0 else "$-$") + f"{abs(100 * x):.1f}"


def pp_ci(lo: float, hi: float) -> str:
    # every interval of C excludes zero, which the caption states, so no bold marking
    return rf"\ci{{{pp(lo)}}}{{{pp(hi)}}}"


def tide_table() -> None:
    s3, s4 = json.loads(S3.read_text()), json.loads(S4.read_text())
    lines = []
    for ratio, seed in PAIRS:
        r = s3 if seed == 201 else s4
        n, sl = r["arms"][f"Tide-{ratio}-s{seed}"], r["arms"][f"Tide-{ratio}-slow-s{seed}"]
        p = r["pairs"][f"{ratio}-s{seed}"]

        def L(a: dict, m: str) -> str:
            return lift(a["methods"][m]["auprc"] / a["rate"])

        if seed == 202 and ratio == "HI":
            lines.append(r"\midrule")
        name = f"{ratio}, {seed}" + (r"$^\dagger$" if seed == 201 else "")
        lines.append(" & ".join([name, f"{100 * n['rate']:.2f}, {100 * sl['rate']:.2f}", L(n, "48h"), L(n, "288h"), L(sl, "48h"), L(sl, "288h"),
                                 L(n, "match_m48"), L(sl, "match_m288"), pp(p["C_detector"]),
                                 pp_ci(*p["ci_C_detector"])]) + r" \\")
    out = Path(__file__).with_name("table_tide.tex")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    results_table()
    tide_table()
