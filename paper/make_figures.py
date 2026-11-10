"""Figure of the paper: the pre-registered test on fresh Tide data (results/v4/tide_fresh/report.json).

Test lift (AUPRC divided by the share of positives) of the detector with a 48 h and a 288 h window and of the fused ranking,
on the four fresh datasets. The numbers are also in Table II, so the figure needs no other reading aid.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).with_name("figures")
ROWS = [("Tide-HI-s201", "Tide-HI"), ("Tide-LI-s201", "Tide-LI"), ("Tide-HI-slow-s201", "Tide-HI, slowed"), ("Tide-LI-slow-s201", "Tide-LI, slowed")]
SERIES = [("48h", "48 h window", "o", "#2a78d6"), ("288h", "288 h window", "s", "#eb6834"), ("mix", "fused ranking", "D", "#1baf7a")]
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["STIXGeneral", "DejaVu Serif"], "mathtext.fontset": "stix",
    "font.size": 7.5, "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 6.8,
    "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42, "ps.fonttype": 42,
})


def main() -> None:
    OUT.mkdir(exist_ok=True)
    r = json.loads((ROOT / "results/v4/tide_fresh/report.json").read_text())
    fig, ax = plt.subplots(figsize=(3.45, 1.55))
    for i, (key, _) in enumerate(ROWS):
        d = r[key]
        v = [d["methods"][m]["auprc"] / d["rate"] for m, *_ in SERIES]
        ax.plot([min(v), max(v)], [i, i], color=GRID, lw=1.2, zorder=1)
        for (m, _, mk, c), x in zip(SERIES, v):
            ax.scatter(x, i, s=26, marker=mk, color=c, edgecolor="white", lw=0.8, zorder=3)
    ax.set_yticks(range(len(ROWS)), [f"{n} ({100 * r[k]['hops_within_48h']:.0f}%)" for k, n in ROWS])
    ax.set_ylim(len(ROWS) - 0.5, -0.6)
    ax.axhline(1.5, color=GRID, lw=0.8)
    ax.set_xscale("log"); ax.set_xlim(1, 50)
    ax.set_xticks([1, 2, 5, 10, 20, 50], ["1", "2", "5", "10", "20", "50"])
    ax.grid(axis="x", color=GRID, lw=0.5); ax.set_axisbelow(True); ax.tick_params(axis="y", length=0)
    ax.set_xlabel("test AUPRC relative to chance (lift, log scale)")
    h = [ax.scatter([], [], s=26, marker=mk, color=c, label=lab) for _, lab, mk, c in SERIES]
    fig.legend(handles=h, loc="lower center", bbox_to_anchor=(0.55, 0.95), ncol=3, frameon=False, handletextpad=0.2, columnspacing=1.0)
    fig.savefig(OUT / "tide.pdf", bbox_inches="tight", pad_inches=0.02)
    fig.savefig(OUT / "tide.png", dpi=220, bbox_inches="tight", pad_inches=0.02)


if __name__ == "__main__":
    main()
