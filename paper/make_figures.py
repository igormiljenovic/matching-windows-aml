"""Figures of the paper, generated from results/ (run after scripts/final_report.py).

Fig. 2  left:  calibration on normal test traffic at alpha = 1e-3 (worst single component under
               null-ensemble calibration vs. the frozen-v2 combined p-value), target band shaded.
        right: test AUPRC divided by the positive rate (chance level) for the frozen-v2 score
               (nested and flat null) and the best baseline.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import polars as pl  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
OUT = Path(__file__).with_name("figures")
PRIMARY = "dbl_fisher_wo_fans"
# rows top to bottom: held-out main, development and seen main, boundary controls
ORDER = ["HI-Medium", "LI-Medium", "ETH-Phishing", "HI-Small", "LI-Small", "TransXion", "SAML-D",
         "Tide-HI", "Tide-LI", "PaySim", "Elliptic"]  # same order as Table II
GROUP_BREAKS = [3, 9]  # separators after these many rows
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
GRAY, INK, MUTED, GRID = "#8a8985", "#0b0b0b", "#52514e", "#e4e3df"

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["STIXGeneral", "DejaVu Serif"], "mathtext.fontset": "stix",
    "font.size": 7.5, "axes.labelsize": 7.5, "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 6.8,
    "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42, "ps.fonttype": 42,
})


def calib_rows() -> list[dict]:
    rows = []
    for d in ORDER:
        c = pl.read_csv(R / f"exp_ensemble/{d}_metis64_R20/calibration_test.csv").filter(pl.col("alpha") == 0.001)
        comps = {k: float(c[k][0]) for k in ("cons", "chain", "s_choice")}
        worst = max(comps, key=comps.get)
        rows.append({"d": d, "v2": float(c["observed_normal"][0]), "worst": comps[worst], "which": worst})
    return rows


def style(ax, n):
    ax.set_ylim(n - 0.5, -0.5)
    ax.set_yticks(range(n))
    for b in GROUP_BREAKS:
        ax.axhline(b - 0.5, color=GRID, lw=0.8)
    ax.grid(axis="x", color=GRID, lw=0.5, which="major")
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    crit = {x["dataset"]: x for x in json.loads((ROOT / "docs/final_criteria_v2.json").read_text())["datasets"]}
    cal = calib_rows()
    n = len(ORDER)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.16, 2.55), sharey=True, gridspec_kw={"wspace": 0.08})

    # left: calibration
    a1.axvspan(5e-4, 2e-3, color=BLUE, alpha=0.10, lw=0)
    a1.axvline(1e-3, color=BLUE, lw=0.6, ls=(0, (2, 2)))
    for i, r in enumerate(cal):
        a1.plot([r["v2"], r["worst"]], [i, i], color=GRID, lw=1.2, zorder=1)
        a1.scatter(r["worst"], i, s=22, marker="s", color=ORANGE, edgecolor="white", lw=0.8, zorder=3)
        a1.scatter(r["v2"], i, s=26, marker="o", color=BLUE, edgecolor="white", lw=0.8, zorder=4)
    a1.set_xscale("log"); a1.set_xlim(5e-6, 1)
    a1.set_yticks(range(n), ORDER)
    style(a1, n)
    a1.set_xlabel(r"(a) fraction of normal test traffic with $p \leq 10^{-3}$")

    # right: AUPRC relative to chance (the positive rate of the test set)
    a2.axvline(1.0, color=MUTED, lw=0.6, ls=(0, (2, 2)))
    a2.text(1.0, -0.45, " chance", fontsize=6.3, color=MUTED, va="top", ha="left")
    for i, d in enumerate(ORDER):
        a = crit[d]["auprc"]; b = crit[d]["best_baseline"]
        chance = crit[d]["positives"] / crit[d]["n"]
        vals = [a[b] / chance, a[f"{PRIMARY}_flat"] / chance, a[PRIMARY] / chance]
        a2.plot([min(vals), max(vals)], [i, i], color=GRID, lw=1.2, zorder=1)
        a2.scatter(vals[0], i, s=24, marker="D", color=GRAY, edgecolor="white", lw=0.8, zorder=2)
        a2.scatter(vals[1], i, s=22, marker="^", color=AQUA, edgecolor="white", lw=0.8, zorder=3)
        a2.scatter(vals[2], i, s=26, marker="o", color=BLUE, edgecolor="white", lw=0.8, zorder=4)
        lo, hi = crit[d]["ci"][PRIMARY]["ci"]
        a2.plot([lo / chance, hi / chance], [i, i], color=BLUE, lw=0.9, zorder=3)
    a2.set_xscale("log"); a2.set_xlim(0.4, 250)
    style(a2, n)
    h = [a2.scatter([], [], s=26, marker="o", color=BLUE, label="ours (frozen-v2, nested null; 95% CI)"),
         a2.scatter([], [], s=22, marker="^", color=AQUA, label="ours, flat null"),
         a2.scatter([], [], s=24, marker="D", color=GRAY, label="best baseline"),
         a2.scatter([], [], s=22, marker="s", color=ORANGE, label="worst single component, null-only calibration")]
    fig.legend(handles=h, loc="lower center", bbox_to_anchor=(0.5, 0.93), ncol=4, frameon=False,
               handletextpad=0.2, columnspacing=1.2)
    a2.set_xlabel("(b) test AUPRC relative to chance (lift, log scale)")
    for ax in (a1,):  # group labels only where the right edge is empty
        for lab, y in (("held out", 0), ("dev. / seen", 3), ("control", 9)):
            ax.text(1.0, y - 0.35, lab, transform=ax.get_yaxis_transform(), ha="right", va="top",
                    fontsize=6.3, color=MUTED, style="italic")
    fig.savefig(OUT / "results.pdf", bbox_inches="tight", pad_inches=0.02)
    fig.savefig(OUT / "results.png", dpi=200, bbox_inches="tight", pad_inches=0.02)
    for r in cal:
        print(r)


if __name__ == "__main__":
    main()
