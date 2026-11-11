"""Figure of the paper: the window-by-speed contrast in the paired Tide test (stages 3 and 4).

For each pair (illicit ratio, seed), C = [AUPRC(288 h) - AUPRC(48 h)] slowed minus the same at normal speed, in percentage
points, with its 95% cluster bootstrap interval (2000 replicates), for the detector, plain amount-and-time matching and
matching with a candidate-count control. Seed 201 is the reanalysis of stage 3 (results/v4/stage4/reanalysis_s201.json),
seeds 202-204 are stage 4 (results/v4/stage4/report.json).
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).with_name("figures")
PAIRS = [("HI", 201), ("LI", 201), ("HI", 202), ("LI", 202), ("HI", 203), ("LI", 203), ("HI", 204), ("LI", 204)]
SERIES = [("detector", "detector", "o", "#2a78d6"), ("match_m", "matching, count control", "s", "#eb6834"),
          ("match", "plain matching", "D", "#1baf7a")]
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["STIXGeneral", "DejaVu Serif"], "mathtext.fontset": "stix",
    "font.size": 7.5, "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 6.8,
    "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42, "ps.fonttype": 42,
})


def main() -> None:
    OUT.mkdir(exist_ok=True)
    s3 = json.loads((ROOT / "results/v4/stage4/reanalysis_s201.json").read_text())
    s4 = json.loads((ROOT / "results/v4/stage4/report.json").read_text())
    fig, ax = plt.subplots(figsize=(3.45, 2.0))
    offs = [-0.22, 0.0, 0.22]
    for i, (ratio, seed) in enumerate(PAIRS):
        p = (s3 if seed == 201 else s4)["pairs"][f"{ratio}-s{seed}"]
        for (key, _, mk, c), o in zip(SERIES, offs):
            v, (lo, hi) = 100 * p[f"C_{key}"], p[f"ci_C_{key}"]
            ax.plot([100 * lo, 100 * hi], [i + o, i + o], color=c, lw=1.0, zorder=2)
            ax.scatter(v, i + o, s=16, marker=mk, color=c, edgecolor="white", lw=0.6, zorder=3)
    ax.set_yticks(range(len(PAIRS)), [f"{r}, {s}" + ("*" if s == 201 else "") for r, s in PAIRS])
    ax.set_ylim(len(PAIRS) - 0.5, -0.6)
    ax.axhline(1.5, color=GRID, lw=0.8)
    ax.axvline(0, color=MUTED, lw=0.6)
    ax.set_xlim(-0.5, 8.5)
    ax.grid(axis="x", color=GRID, lw=0.5); ax.set_axisbelow(True); ax.tick_params(axis="y", length=0)
    ax.set_xlabel("contrast $C$ of 288 h minus 48 h, slowed minus normal (AUPRC, pp)")
    h = [ax.scatter([], [], s=16, marker=mk, color=c, label=lab) for _, lab, mk, c in SERIES]
    fig.legend(handles=h, loc="lower center", bbox_to_anchor=(0.55, 0.95), ncol=3, frameon=False, handletextpad=0.2,
               columnspacing=0.9)
    fig.savefig(OUT / "tide.pdf", bbox_inches="tight", pad_inches=0.02)
    fig.savefig(OUT / "tide.png", dpi=220, bbox_inches="tight", pad_inches=0.02)


if __name__ == "__main__":
    main()
