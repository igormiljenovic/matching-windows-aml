"""Regions: the spatial units of the regional and global scales.

Regions are a k-way partition of the account graph observed in the burn-in period, so that
they double as the shards of a distributed store. Accounts that first appear later are
assigned on arrival to the region of their first counterparty with a known region
(LDG-style streaming assignment), or by hash if none is known.
"""
from __future__ import annotations

import numpy as np
import polars as pl


def burn_in_graph(df: pl.DataFrame, t_end: int) -> pl.DataFrame:
    """Undirected weighted edge list (a < b, w = number of transactions) of the burn-in period."""
    return (
        df.filter((pl.col("t") < t_end) & (pl.col("src") != pl.col("dst")))
        .select(pl.min_horizontal("src", "dst").alias("a"), pl.max_horizontal("src", "dst").alias("b"))
        .group_by("a", "b").agg(pl.len().alias("w"))
    )


def _csr(edges: pl.DataFrame, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    a = edges["a"].to_numpy(); b = edges["b"].to_numpy(); w = edges["w"].to_numpy()
    u = np.concatenate([a, b]); v = np.concatenate([b, a]); ww = np.concatenate([w, w])
    order = np.lexsort((v, u))
    u, v, ww = u[order], v[order], ww[order]
    xadj = np.zeros(n + 1, dtype=np.int64)
    np.add.at(xadj, u + 1, 1)
    return np.cumsum(xadj), v.astype(np.int64), ww.astype(np.int64)


def partition_metis(edges: pl.DataFrame, n: int, k: int, imbalance: float = 0.05, seed: int = 0) -> np.ndarray:
    import pymetis
    xadj, adjncy, w = _csr(edges, n)
    opts = pymetis.Options(ufactor=int(round(imbalance * 1000)), seed=seed)
    _, parts = pymetis.part_graph(k, xadj=xadj, adjncy=adjncy, eweights=w, options=opts)
    return np.asarray(parts, dtype=np.int32)


def partition_leiden(edges: pl.DataFrame, n: int, resolution: float = 1.0, seed: int = 0) -> np.ndarray:
    import igraph as ig
    import leidenalg
    g = ig.Graph(n=n, edges=list(zip(edges["a"].to_list(), edges["b"].to_list())))
    g.es["weight"] = edges["w"].to_list()
    part = leidenalg.find_partition(g, leidenalg.RBConfigurationVertexPartition, weights="weight",
                                    resolution_parameter=resolution, seed=seed)
    return np.asarray(part.membership, dtype=np.int32)


def assign_regions(df: pl.DataFrame, t_burn_end: int, n_accounts: int, method: str = "metis",
                   k: int = 64, seed: int = 0, **kw) -> np.ndarray:
    """Region id per account (length n_accounts)."""
    edges = burn_in_graph(df, t_burn_end)
    seen = np.zeros(n_accounts, dtype=bool)
    seen[edges["a"].to_numpy()] = True; seen[edges["b"].to_numpy()] = True
    if method == "metis":
        region = partition_metis(edges, n_accounts, k, seed=seed, **kw)
    elif method == "leiden":
        region = partition_leiden(edges, n_accounts, seed=seed, **kw)
    elif method == "hash":
        region = (np.arange(n_accounts) * 2654435761 % (2**32) % k).astype(np.int32)
    else:
        raise ValueError(method)
    region = np.where(seen, region, -1).astype(np.int32)

    # streaming assignment of accounts first seen after burn-in, in arrival order
    later = df.filter((pl.col("t") >= t_burn_end) & (pl.col("src") != pl.col("dst")))
    src = later["src"].to_numpy(); dst = later["dst"].to_numpy()
    n_regions = int(region.max()) + 1
    rng = np.random.default_rng(seed)
    for u, v in zip(src, dst):
        for a, b in ((u, v), (v, u)):
            if region[a] < 0:
                region[a] = region[b] if region[b] >= 0 else rng.integers(n_regions)
    region[region < 0] = rng.integers(n_regions, size=int((region < 0).sum()))
    return region
