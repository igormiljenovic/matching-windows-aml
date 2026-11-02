"""Benchmark datasets in a unified schema.

Every processed table has, per transaction, sorted by time:
  t (int64 minutes since start), src, dst (int32 dense ids), amount_usd (float64, NaN if unknown),
  fmt (categorical channel/payment format), label (int8, transaction level; 0 if only account
  labels exist), pattern (categorical typology or null), attempt (int32 attempt id or -1).
Account-level labels, when a dataset has them, are stored as <name>_account_labels.parquet
(columns: id, label).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from nna.eval.protocol import Periods

ROOT = Path(__file__).resolve().parents[3]
PROCESSED = ROOT / "data" / "processed"
DAY = 1440


@dataclass(frozen=True)
class Spec:
    file: str                  # processed parquet stem
    label_level: str = "tx"    # "tx" or "account"
    has_amount: bool = True
    role: str = "main"         # "main" or "control" (boundary controls, K1 not expected)
    synthetic: bool = True
    heldout: bool = True       # labels may only be inspected in the final, frozen evaluation


DATASETS: dict[str, Spec] = {
    "HI-Small": Spec("ibm_HI-Small", heldout=False),
    "LI-Small": Spec("ibm_LI-Small", heldout=False),
    "HI-Medium": Spec("ibm_HI-Medium"),
    "LI-Medium": Spec("ibm_LI-Medium"),
    "SAML-D": Spec("samld", heldout=False),
    "TransXion": Spec("transxion", heldout=False),
    "Tide-HI": Spec("tide_HI", heldout=False),
    "Tide-LI": Spec("tide_LI", heldout=False),
    "ETH-Phishing": Spec("eth_phishing", label_level="account", synthetic=False),
    "PaySim": Spec("paysim", role="control"),
    "Elliptic": Spec("elliptic", label_level="account", has_amount=False, role="control", synthetic=False),
}


# v3 evaluation (new held-out data): time segments of the IBM Large splits (scripts/v3/segment_large.py)
for _f in sorted(PROCESSED.glob("ibm_*-Large_s*.parquet")):
    _split, _seg = _f.stem[len("ibm_"):].rsplit("_s", 1)
    DATASETS[f"{_split}-s{_seg}"] = Spec(_f.stem)
# v3 evaluation: AMLGentex datasets generated with scripts/v3/generate_amlgentex.sh
for _f in sorted(PROCESSED.glob("amlgentex_*.parquet")):
    if not _f.stem.endswith("_accounts"):
        DATASETS["AMLGentex-" + _f.stem[len("amlgentex_"):]] = Spec(_f.stem)
# v4 development (docs/PLAN_v4.md, E3): whole Large splits, without the 16-day blocks
for _f in sorted(PROCESSED.glob("ibm_*-Large_full.parquet")):
    DATASETS[_f.stem[len("ibm_"):-len("_full")] + "-full"] = Spec(_f.stem)
# v4 evaluation (docs/PLAN_v4.md): new datasets. Their stream files hold no labels; the labels are in a separate file
# that only the final evaluation reads (nna.data.adapters.seal). Kind: "tx" or "eth" (account labels, real data).
for _f in sorted(PROCESSED.glob("fresh_*.parquet")):
    if not _f.stem.endswith(("_accounts", "_labels")):
        _kind, _name = _f.stem[len("fresh_"):].split("_", 1)
        DATASETS[f"F-{_name}"] = Spec(_f.stem, label_level="account" if _kind == "eth" else "tx", synthetic=_kind != "eth")
# v4 development (docs/PLAN_v4.md, E2): seen datasets with a changed tempo of the attempts (scripts/v4/exp_stretch.py)
for _f in sorted(PROCESSED.glob("stretch_*.parquet")):
    _base, _tag = _f.stem[len("stretch_"):].rsplit("_", 1)
    DATASETS[f"{_base}-{_tag}"] = Spec(_f.stem, heldout=False)


def periods_for(df: pl.DataFrame, coverage: float = 0.995, fractions=(0.4, 0.3, 0.3)) -> Periods:
    """Split the active span (fewest leading days holding `coverage` of transactions) 40/30/30."""
    day = (df["t"] // DAY).to_numpy()
    counts = np.bincount(day)
    active = int(np.searchsorted(np.cumsum(counts) / counts.sum(), coverage) + 1)
    b = max(1, int(round(active * fractions[0])))
    v = max(b + 1, int(round(active * (fractions[0] + fractions[1]))))
    return Periods(b, v, max(v + 1, active))


def load(name: str) -> tuple[pl.DataFrame, Spec]:
    spec = DATASETS[name]
    return pl.read_parquet(PROCESSED / f"{spec.file}.parquet"), spec


def account_labels(name: str) -> pl.DataFrame | None:
    p = PROCESSED / f"{DATASETS[name].file}_account_labels.parquet"
    return pl.read_parquet(p) if p.exists() else None


def available() -> list[str]:
    return [n for n, s in DATASETS.items() if (PROCESSED / f"{s.file}.parquet").exists()]


def guard_labels(name: str, final: bool) -> None:
    """Refuse label-based evaluation of a held-out dataset outside the final frozen run."""
    if DATASETS[name].heldout and not final:
        raise PermissionError(f"{name} is held out (docs/PREREGISTRATION.md); pass --final only for the frozen run")
