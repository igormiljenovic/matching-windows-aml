"""Convert raw benchmark files into the unified schema (see nna.data.registry)."""
from __future__ import annotations

import argparse

import polars as pl

from nna.data import adapters, registry

JOBS = {
    "SAML-D": adapters.samld,
    "PaySim": adapters.paysim,
    "Tide-HI": lambda: adapters.tide("HI"),
    "Tide-LI": lambda: adapters.tide("LI"),
    "Elliptic": adapters.elliptic,
    "ETH-Phishing": adapters.eth_phishing,
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("datasets", nargs="+", choices=list(JOBS))
    for name in ap.parse_args().datasets:
        df = JOBS[name]()
        p = registry.periods_for(df)
        print(f"{name}: {df.height:,} tx | {pl.concat([df['src'], df['dst']]).n_unique():,} accounts | "
              f"{df['t'].max() / 1440:.0f} days | label rate {df['label'].mean():.5f} | {p}")


if __name__ == "__main__":
    main()
