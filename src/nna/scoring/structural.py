"""Structural comparison with the nested null ensemble (frozen v3 component).

Frozen from pilot iteration 3 (pilot/structural/structural_pilot_v3.py) on development data only;
nothing below may be tuned on the v3 evaluation datasets.

For every account a and day d, on the distinct directed pairs of the 48 h window ending with day d:
  fin, fout      distinct senders to / receivers of a
  hub            min(fin, fout)
  sg_src, sg_dst distinct b (s) reached as a -> x -> b (s -> x -> a) through >= 2 distinct x
  cyc            distinct x on a 2- or 3-cycle through a
  sg_src_amt, sg_dst_amt   as sg_*, counting only flows whose window totals agree within 10 %
  pt             distinct matched (a, b) flows passing through a
Intermediaries with more than HUB distinct counterparties in the window are skipped.

Each statistic gets p = max(p_ensemble, p_recent): against synthetic accounts of the same stratum and
day (R synthetic streams from the null), and against observed accounts of the same stratum on the
REF_DAYS preceding days. Strata: (region, sending-activity bin, burn-in in-degree bin) for the nested
null, without the region for the flat null. The account-day score is Fisher's -sum log p, calibrated
the same way (synthetic account-days of the day, observed account-days of the preceding days). A
transaction gets p_struct = min(1, 2 min(p_sender, p_receiver)); v3 = Fisher of p_v2 and p_struct.

Memory: synthetic streams are reduced to per-(day, stratum, value) histograms as they are generated,
so the reference needs no per-account storage; only a TARGET_FRAC subsample of two members is kept to
calibrate the score.
"""
from __future__ import annotations

import numpy as np
import polars as pl

from nna.eval.protocol import DAY
from nna.scoring.combine import conformal_p

STATS = ["fin", "fout", "hub", "sg_src", "sg_dst", "cyc", "sg_src_amt", "sg_dst_amt", "pt"]
HUB = 50
MATCH = float(np.log(1.1))
REF_DAYS = 3
TARGET_FRAC = 0.25


def day_slices(t: np.ndarray, days: list[int]) -> dict[int, tuple[int, int]]:
    """Row range of the 48 h window ending with each day in a time-sorted stream."""
    return {d: (int(np.searchsorted(t, (d - 1) * DAY, "left")), int(np.searchsorted(t, (d + 1) * DAY, "left")))
            for d in days}


def window_stats(w: pl.DataFrame, day: int) -> pl.DataFrame:
    """Structural statistics per account for one window (rows of the 48 h window ending with `day`)."""
    e = w.group_by("src", "dst").agg(pl.col("amount_usd").fill_nan(0).fill_null(0).sum().alias("amt"))
    fin = e.group_by("dst").agg(pl.len().alias("fin")).rename({"dst": "a"})
    fout = e.group_by("src").agg(pl.len().alias("fout")).rename({"src": "a"})
    deg = pl.concat([e.select(pl.col("src").alias("a")), e.select(pl.col("dst").alias("a"))]).group_by("a").len()
    small = deg.filter(pl.col("len") <= HUB).select(pl.col("a").alias("x"))
    e1 = e.rename({"src": "a", "dst": "x", "amt": "amt1"}).join(small, on="x")
    e2 = e.rename({"src": "x", "dst": "b", "amt": "amt2"})
    two = (e1.join(e2, on="x").filter(pl.col("a") != pl.col("b"))
           .with_columns(((pl.col("amt1").clip(lower_bound=1e-2).log() - pl.col("amt2").clip(lower_bound=1e-2).log()).abs()
                          <= MATCH).alias("m")))
    sg = two.group_by("a", "b").agg(pl.col("x").n_unique().alias("k"),
                                    pl.col("x").filter(pl.col("m")).n_unique().alias("k_amt"))
    sg_src = sg.filter(pl.col("k") >= 2).group_by("a").agg(pl.len().alias("sg_src"))
    sg_dst = sg.filter(pl.col("k") >= 2).group_by("b").agg(pl.len().alias("sg_dst")).rename({"b": "a"})
    sg_src_amt = sg.filter(pl.col("k_amt") >= 2).group_by("a").agg(pl.len().alias("sg_src_amt"))
    sg_dst_amt = sg.filter(pl.col("k_amt") >= 2).group_by("b").agg(pl.len().alias("sg_dst_amt")).rename({"b": "a"})
    pt = two.filter(pl.col("m")).group_by("x").agg(pl.len().alias("pt")).rename({"x": "a"})
    c2 = (e1.select("a", "x").join(e.select(pl.col("src").alias("x"), pl.col("dst").alias("a2")), on="x")
          .filter(pl.col("a") == pl.col("a2")).select("a", "x"))
    c3 = (two.select("a", "x", "b").join(e.select(pl.col("src").alias("b"), pl.col("dst").alias("a2")), on="b")
          .filter(pl.col("a") == pl.col("a2")).select("a", "x"))
    cyc = pl.concat([c2, c3]).unique().group_by("a").agg(pl.len().alias("cyc"))
    acc = pl.concat([e.select(pl.col("src").alias("a")), e.select(pl.col("dst").alias("a"))]).unique()
    sent = w.group_by("src").agg(pl.len().alias("n_sent")).rename({"src": "a"})
    out = acc
    for t in (fin, fout, sg_src, sg_dst, cyc, sg_src_amt, sg_dst_amt, pt, sent):
        out = out.join(t, on="a", how="left")
    cols = [c for c in STATS if c != "hub"] + ["n_sent"]
    out = out.with_columns([pl.col(c).fill_null(0).cast(pl.UInt32) for c in cols])
    return out.with_columns(pl.min_horizontal("fin", "fout").alias("hub"), pl.lit(day, dtype=pl.Int32).alias("day"))


def stream_stats(d: pl.DataFrame, days: list[int]) -> pl.DataFrame:
    """window_stats for every day of a time-sorted stream (windows sliced by row range, not filtered)."""
    sl = day_slices(d["t"].to_numpy(), days)
    return pl.concat([window_stats(d.slice(a, b - a), dd) for dd, (a, b) in sl.items()])


def strata(s: pl.DataFrame, region: np.ndarray, indeg_bin: np.ndarray, nested: bool) -> pl.DataFrame:
    a = s["a"].to_numpy()
    key = (np.floor(np.log2(1 + s["n_sent"].to_numpy())).astype(np.int64) * 16 + indeg_bin[a]) * 1000
    if nested:
        key = key + region[a]
    return s.with_columns(pl.Series("key", key))


class Hist:
    """Per-statistic reference histograms over (day, key, value), accumulated member by member."""

    def __init__(self) -> None:
        self.h: dict[str, pl.DataFrame | None] = {c: None for c in STATS}

    def add(self, s: pl.DataFrame) -> None:
        for c in STATS:
            new = s.group_by("day", "key", pl.col(c).alias("v")).len()
            old = self.h[c]
            self.h[c] = new if old is None else pl.concat([old, new]).group_by("day", "key", "v").agg(pl.col("len").sum())

    def shifted(self, days: list[int]) -> "Hist":
        """The histograms of days d-REF_DAYS..d-1, relabelled as reference of day d (recent observed traffic)."""
        out = Hist()
        for c in STATS:
            h = self.h[c]
            out.h[c] = (pl.concat([h.with_columns((pl.col("day") + k).alias("day")) for k in range(1, REF_DAYS + 1)])
                        .filter(pl.col("day").is_in(days)).group_by("day", "key", "v").agg(pl.col("len").sum()))
        return out

    def pvalues(self, target: pl.DataFrame) -> pl.DataFrame:
        """Per statistic p = (1 + #ref >= x) / (N + 1) in the target's (day, key) stratum (p = 1 if empty)."""
        tgt = target.with_row_index("_rid")
        out = tgt.select("_rid", "a", "day", "key")
        for c in STATS:
            h = self.h[c]
            tot = h.group_by("day", "key").agg(pl.col("len").sum().alias("N"))
            ge = (h.sort("day", "key", "v", descending=[False, False, True])
                  .with_columns(pl.col("len").cum_sum().over("day", "key").alias("n_ge"))
                  .select("day", "key", "v", "n_ge").sort("v"))
            r = tgt.select("_rid", "day", "key", pl.col(c).alias("v")).sort("v")
            m = (r.join_asof(ge, on="v", by=["day", "key"], strategy="forward", check_sortedness=False)
                 .join(tot, on=["day", "key"], how="left"))
            m = m.select("_rid", ((1 + pl.col("n_ge").fill_null(0)) / (1 + pl.col("N").fill_null(0))).alias(f"p_{c}"))
            out = out.join(m, on="_rid")
        return out.sort("_rid").drop("_rid")


def double_score(target: pl.DataFrame, ens: Hist, recent: Hist) -> pl.DataFrame:
    """Per statistic p = max(p_ensemble, p_recent) and the Fisher score of the account-day."""
    pe = ens.pvalues(target)
    pr = recent.pvalues(target).select([pl.col(f"p_{c}").alias(f"r_{c}") for c in STATS])
    out = pl.concat([pe, pr], how="horizontal").with_columns(
        [pl.max_horizontal(f"p_{c}", f"r_{c}").cast(pl.Float32).alias(f"p_{c}") for c in STATS]).drop([f"r_{c}" for c in STATS])
    return out.with_columns((-pl.sum_horizontal([pl.col(f"p_{c}").log() for c in STATS])).alias("struct"))


def calibrate(real: pl.DataFrame, syn_targets: pl.DataFrame) -> pl.DataFrame:
    """p_struct = max(score vs synthetic account-days of the day, score vs observed account-days of the
    REF_DAYS preceding days); the recent part is skipped while fewer than 100 earlier rows exist."""
    parts = []
    for r in real.partition_by("day"):
        dd = r["day"][0]
        x = r["struct"].to_numpy()
        cal = syn_targets.filter(pl.col("day") == dd)["struct"].to_numpy()
        p_e = conformal_p(cal, x) if len(cal) else np.ones_like(x)
        prev = real.filter((pl.col("day") >= dd - REF_DAYS) & (pl.col("day") < dd))["struct"].to_numpy()
        p_r = conformal_p(prev, x) if len(prev) >= 100 else np.zeros_like(x)
        parts.append(r.with_columns(pl.Series("p_struct", np.maximum(p_e, p_r))))
    return pl.concat(parts).sort("day", "a")
