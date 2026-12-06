"""Temporal money-flow ranking after FaSTMAN (Tariq and Hassani, ECML PKDD 2023 Workshops).

Reimplemented from the description in the paper (Sections 4.1-4.4) and the authors' example notebook; their code has no
license, so none of it is copied here. The steps:

1. Temporal graph T of sequential transactions: an edge s -> d whenever the receiver of s is the sender of d and
   t_s < t_d < t_s + window ("looking ahead" by the window, Definition 1).
2. Second-order co-occurrence: nodes are account pairs f -> b. For an edge s -> d of T, the source pair of s and the
   destination pair of d co-occur; as in the notebook, co-occurrences are counted once per distinct moment (the latest
   t_s among the source-pair transactions that precede one d).
3. Weight (Definition 2): W = max(P, P'), P = count / count of the source pair with any successor pair,
   P' = count / count of the destination pair with any predecessor pair. Edges of T with W < min_weight are removed.
4. Communities: Leiden with modularity on the weighted, directed remaining edges (leidenalg, fixed seed).
5. Ranking (not part of FaSTMAN; the authors' risk criteria are undisclosed): a community scores its longest
   time-respecting chain of transactions plus a pass-through term in [0, 1], min(r, 1/r) with r the amount received by
   its sink accounts over the amount sent by its dispense accounts (C2 of the paper in a continuous form). Every
   transaction gets the score of its community; transactions on no remaining edge score 0.
No labels are used.
"""
from __future__ import annotations

import numpy as np
import polars as pl
from numba import njit


def temporal_edges(t: np.ndarray, src: np.ndarray, dst: np.ndarray, n_acc: int, window: int) -> tuple[np.ndarray, np.ndarray]:
    """Edges (s, d) of the temporal graph; t and window in the same unit."""
    order = np.argsort(dst, kind="stable").astype(np.int64)
    in_ptr = np.zeros(n_acc + 1, dtype=np.int64)
    np.add.at(in_ptr, dst + 1, 1)
    in_ptr = np.cumsum(in_ptr)
    cnt = _count_edges_fast(t, src, in_ptr, order, window)
    offs = np.zeros(len(t) + 1, dtype=np.int64)
    offs[1:] = np.cumsum(cnt)
    es = np.empty(offs[-1], dtype=np.int32); ed = np.empty(offs[-1], dtype=np.int32)
    _fill_edges_fast(t, src, in_ptr, order, window, offs, es, ed)
    return es, ed


@njit(cache=True)
def _range(t, in_ptr, in_idx, b, td, window):
    # inflows of b are in time order (stable sort of a time-sorted stream); find those with td - window < t_s < td
    lo = in_ptr[b]; hi = in_ptr[b + 1]
    a, z = lo, hi
    while a < z:  # first inflow with t_s > td - window
        m = (a + z) // 2
        if t[in_idx[m]] > td - window:
            z = m
        else:
            a = m + 1
    first = a
    a, z = first, hi
    while a < z:  # first inflow with t_s >= td
        m = (a + z) // 2
        if t[in_idx[m]] >= td:
            z = m
        else:
            a = m + 1
    return first, a


@njit(cache=True)
def _count_edges_fast(t, src, in_ptr, in_idx, window):
    n = len(t)
    cnt = np.zeros(n, dtype=np.int64)
    for d in range(n):
        f, e = _range(t, in_ptr, in_idx, src[d], t[d], window)
        cnt[d] = e - f
    return cnt


@njit(cache=True)
def _fill_edges_fast(t, src, in_ptr, in_idx, window, offs, es, ed):
    n = len(t)
    for d in range(n):
        f, e = _range(t, in_ptr, in_idx, src[d], t[d], window)
        p = offs[d]
        for k in range(f, e):
            es[p] = in_idx[k]; ed[p] = d; p += 1


def weights(t: np.ndarray, pair: np.ndarray, es: np.ndarray, ed: np.ndarray) -> np.ndarray:
    """Co-occurrence weight W = max(P, P') of every edge of T (Definition 2), counted once per distinct moment.

    numpy only, to keep the memory low for tens of millions of edges."""
    npair = np.int64(pair.max()) + 1
    ps = pair[es].astype(np.int64)
    key = ps * npair + pair[ed]                       # (source pair, destination pair)
    grp = ps * np.int64(len(t)) + ed                  # (source pair, destination transaction)
    o = np.argsort(grp, kind="stable")
    g = grp[o]
    starts = np.flatnonzero(np.r_[True, g[1:] != g[:-1]])
    del g, grp
    moment = np.maximum.reduceat(t[es][o].astype(np.int64), starts)  # latest source-pair transaction before d
    gkey = key[o][starts]
    del o, starts
    o = np.lexsort((moment, gkey))                    # distinct (key, moment)
    gk, mo = gkey[o], moment[o]
    first = np.r_[True, (gk[1:] != gk[:-1]) | (mo[1:] != mo[:-1])]
    ukey, cnt = np.unique(gk[first], return_counts=True)
    del o, gk, mo, first, gkey, moment
    src_total = np.bincount(ukey // npair, weights=cnt)
    dst_total = np.bincount(ukey % npair, weights=cnt, minlength=int(npair))
    wk = np.maximum(cnt / src_total[ukey // npair], cnt / dst_total[ukey % npair])
    return wk[np.searchsorted(ukey, key)]


@njit(cache=True)
def _longest_chain(order, es, ed, comm, n):
    dp = np.ones(n, dtype=np.int64)
    for k in range(len(order)):
        i = order[k]
        s = es[i]; d = ed[i]
        if comm[s] == comm[d] and dp[s] + 1 > dp[d]:
            dp[d] = dp[s] + 1
    return dp


def fastman_scores(t: np.ndarray, src: np.ndarray, dst: np.ndarray, amount: np.ndarray, n_acc: int, *, window: int,
                   min_weight: float = 0.5, seed: int = 0) -> dict[str, np.ndarray | float]:
    """Score per transaction of a time-sorted stream (window in the unit of t) and a few diagnostics."""
    import igraph as ig
    import leidenalg as la

    n = len(t)
    es, ed = temporal_edges(t, src, dst, n_acc, window)
    n_edges = len(es)
    _, pair = np.unique(src.astype(np.int64) * n_acc + dst, return_inverse=True)
    w = weights(t, pair, es, ed)
    keep = w >= min_weight
    es, ed, w = es[keep], ed[keep], w[keep].astype(np.float32)
    del keep
    score = np.zeros(n)
    comm_of = np.full(n, -1, dtype=np.int64)
    if len(es):
        nodes, inv = np.unique(np.concatenate([es, ed]), return_inverse=True)
        g = ig.Graph(n=len(nodes), edges=np.stack([inv[:len(es)], inv[len(es):]], axis=1).tolist(), directed=True)
        g.es["weight"] = w.tolist()
        part = la.find_partition(g, la.ModularityVertexPartition, weights="weight", n_iterations=5, seed=seed)
        comm_of[nodes] = np.asarray(part.membership, dtype=np.int64)
        order = np.argsort(t[ed], kind="stable")
        dp = _longest_chain(order, es, ed, comm_of, n)
        members = nodes
        c = comm_of[members]
        k = int(c.max()) + 1
        chain = np.zeros(k, dtype=np.int64)
        np.maximum.at(chain, c, dp[members])
        # dispense accounts send but do not receive within the community, sink accounts receive but do not send
        df = pl.DataFrame({"c": c, "s": src[members], "r": dst[members], "x": amount[members]})
        senders = df.select("c", pl.col("s").alias("a")).unique()
        receivers = df.select("c", pl.col("r").alias("a")).unique()
        disp = senders.join(receivers, on=["c", "a"], how="anti").with_columns(pl.lit(True).alias("disp"))
        sink = receivers.join(senders, on=["c", "a"], how="anti").with_columns(pl.lit(True).alias("sink"))
        df = (df.join(disp.rename({"a": "s"}), on=["c", "s"], how="left")
                .join(sink.rename({"a": "r"}), on=["c", "r"], how="left"))
        agg = df.group_by("c").agg((pl.col("x") * pl.col("disp").fill_null(False)).sum().alias("out"),
                                   (pl.col("x") * pl.col("sink").fill_null(False)).sum().alias("in"))
        ratio = np.zeros(k)
        cc = agg["c"].to_numpy(); o = agg["out"].to_numpy(); i_ = agg["in"].to_numpy()
        ok = (o > 0) & (i_ > 0)
        r = np.where(ok, i_ / np.where(o > 0, o, 1.0), 0.0)
        ratio[cc] = np.where(ok, np.minimum(r, 1.0 / np.where(r > 0, r, 1.0)), 0.0)
        comm_score = chain + ratio
        score[members] = comm_score[c]
    return {"score": score, "edges": float(n_edges), "kept_edges": float(len(es)),
            "in_community": float((comm_of >= 0).mean())}
