"""FlowScope (Li et al., AAAI 2020), 3-partite version, ported from the official spartan2 code.

Layers: sources A -> middle M -> destinations C, all three being copies of the account set, with
A->M and M->C weights equal to the total amount sent in the evaluated window. For a block S the
objective is
    g(S) = ( sum_{j in M} min(fin_j, fout_j) - alpha * sum_{j in M} |fin_j - fout_j| ) / |S|.
Greedy peeling repeatedly deletes the node of minimum priority (A/C: (1+alpha) * weighted degree;
M: min(fin, fout) - alpha * |fin - fout|) with the same incremental updates as the reference
implementation, and returns the best prefix. Blocks are found one after another after deleting the
edges of the previous block. Transactions inside block b get score (n_blocks - b).
"""
from __future__ import annotations

import numpy as np
import polars as pl
from numba import njit


@njit(cache=True)
def _tree_build(vals):
    size = 1
    while size < len(vals):
        size *= 2
    tree = np.full(2 * size, np.inf)
    tree[size:size + len(vals)] = vals
    for i in range(size - 1, 0, -1):
        tree[i] = min(tree[2 * i], tree[2 * i + 1])
    return tree, size


@njit(cache=True)
def _tree_set(tree, size, i, v):
    i += size
    tree[i] = v
    i //= 2
    while i >= 1:
        tree[i] = min(tree[2 * i], tree[2 * i + 1])
        i //= 2


@njit(cache=True)
def _tree_argmin(tree, size):
    i = 1
    while i < size:
        i = 2 * i if tree[2 * i] <= tree[2 * i + 1] else 2 * i + 1
    return i - size, tree[i]


@njit(cache=True)
def _peel(n, am_ptr, am_idx, am_w, ma_ptr, ma_idx, ma_w, mc_ptr, mc_idx, mc_w, cm_ptr, cm_idx, cm_w,
          alive_e1, alive_e2, alpha):
    # weighted degrees over alive edges
    a_deg = np.zeros(n); fin = np.zeros(n); fout = np.zeros(n); c_deg = np.zeros(n)
    for a in range(n):
        for e in range(am_ptr[a], am_ptr[a + 1]):
            if alive_e1[e]:
                a_deg[a] += am_w[e]; fin[am_idx[e]] += am_w[e]
    for m in range(n):
        for e in range(mc_ptr[m], mc_ptr[m + 1]):
            if alive_e2[e]:
                fout[m] += mc_w[e]; c_deg[mc_idx[e]] += mc_w[e]
    in_a = a_deg > 0; in_m = (fin > 0) | (fout > 0); in_c = c_deg > 0
    big = np.inf
    ta, sa = _tree_build(np.where(in_a, a_deg, big))
    tm, sm = _tree_build(np.where(in_m, (1 + alpha) * np.minimum(fin, fout) - alpha * np.maximum(fin, fout), big))
    tc, sc = _tree_build(np.where(in_c, c_deg, big))
    s_min = 0.0; s_abs = 0.0
    for m in range(n):
        if in_m[m]:
            s_min += min(fin[m], fout[m]); s_abs += abs(fin[m] - fout[m])
    na = in_a.sum(); nm = in_m.sum(); nc = in_c.sum()
    total = na + nm + nc
    order_layer = np.empty(total, dtype=np.int64); order_node = np.empty(total, dtype=np.int64)
    best = -np.inf; best_k = 0; k = 0
    while na > 0 and nm > 0 and nc > 0:
        ia, va = _tree_argmin(ta, sa); ic, vc = _tree_argmin(tc, sc); im, vm = _tree_argmin(tm, sm)
        layer = 0; node = ia; w = va * (1 + alpha)
        if vc * (1 + alpha) < w:
            layer = 2; node = ic; w = vc * (1 + alpha)
        if vm < w:
            layer = 1; node = im
        if layer == 0:
            for e in range(am_ptr[node], am_ptr[node + 1]):
                if not alive_e1[e]:
                    continue
                j = am_idx[e]
                if not in_m[j]:
                    continue
                new = fin[j] - am_w[e]
                tmin = min(fin[j], fout[j])
                if new < tmin:
                    s_min -= tmin - new
                s_abs += abs(new - fout[j]) - abs(fin[j] - fout[j])
                fin[j] = new
                _tree_set(tm, sm, j, min(fin[j], fout[j]) - alpha * abs(fin[j] - fout[j]))
            in_a[node] = False; na -= 1; _tree_set(ta, sa, node, big)
        elif layer == 2:
            for e in range(cm_ptr[node], cm_ptr[node + 1]):
                if not alive_e2[cm_w[e]]:
                    continue
                j = cm_idx[e]
                if not in_m[j]:
                    continue
                new = fout[j] - mc_w[cm_w[e]]
                tmin = min(fin[j], fout[j])
                if new < tmin:
                    s_min -= tmin - new
                s_abs += abs(new - fin[j]) - abs(fin[j] - fout[j])
                fout[j] = new
                _tree_set(tm, sm, j, min(fin[j], fout[j]) - alpha * abs(fin[j] - fout[j]))
            in_c[node] = False; nc -= 1; _tree_set(tc, sc, node, big)
        else:
            s_min -= min(fin[node], fout[node]); s_abs -= abs(fin[node] - fout[node])
            for e in range(mc_ptr[node], mc_ptr[node + 1]):      # its C neighbours lose this weight
                if alive_e2[e] and in_c[mc_idx[e]]:
                    c = mc_idx[e]; c_deg[c] -= mc_w[e]; _tree_set(tc, sc, c, c_deg[c])
            for e in range(ma_ptr[node], ma_ptr[node + 1]):      # its A neighbours lose this weight
                if alive_e1[ma_w[e]] and in_a[ma_idx[e]]:
                    a = ma_idx[e]; a_deg[a] -= am_w[ma_w[e]]; _tree_set(ta, sa, a, a_deg[a])
            in_m[node] = False; nm -= 1; _tree_set(tm, sm, node, big)
        order_layer[k] = layer; order_node[k] = node; k += 1
        sz = na + nm + nc
        g = (s_min - alpha * s_abs) / sz if sz > 0 else -np.inf
        if g >= best:
            best = g; best_k = k
    return order_layer[:k], order_node[:k], best_k, best


def _csr(rows, cols, w, n):
    order = np.lexsort((cols, rows))
    rows, cols, w = rows[order], cols[order], w[order]
    ptr = np.zeros(n + 1, dtype=np.int64); np.add.at(ptr, rows + 1, 1)
    return np.cumsum(ptr), cols.astype(np.int64), w.astype(np.float64), order


def flowscope(df: pl.DataFrame, n_accounts: int, n_blocks: int = 10, alpha: float = 4.0) -> np.ndarray:
    """Transaction scores (block rank) for the transactions in df (one evaluation window)."""
    e = df.group_by("src", "dst").agg(pl.col("amount_usd").sum().alias("w"))
    s = e["src"].to_numpy().astype(np.int64); d = e["dst"].to_numpy().astype(np.int64); w = e["w"].to_numpy()
    n = n_accounts
    am_ptr, am_idx, am_w, _ = _csr(s, d, w, n)                    # A -> M (edge ids = positions)
    eid = np.arange(len(am_idx))
    src_of = np.repeat(np.arange(n), np.diff(am_ptr))
    ma_ptr, ma_idx, ma_eid, _ = _csr(am_idx, src_of, eid.astype(np.float64), n)   # M -> A, value = edge id
    mc_ptr, mc_idx, mc_w = am_ptr, am_idx, am_w                     # M -> C uses the same edge set
    cm_ptr, cm_idx, cm_eid, _ = _csr(am_idx, src_of, eid.astype(np.float64), n)   # C -> M, value = edge id
    ma_eid = ma_eid.astype(np.int64); cm_eid = cm_eid.astype(np.int64)
    alive1 = np.ones(len(am_idx), dtype=np.bool_); alive2 = np.ones(len(am_idx), dtype=np.bool_)
    edge_score = np.zeros(len(am_idx))
    for b in range(n_blocks):
        layer, node, k, _ = _peel(n, am_ptr, am_idx, am_w, ma_ptr, ma_idx, ma_eid.astype(np.int64), mc_ptr, mc_idx,
                                  mc_w, cm_ptr, cm_idx, cm_eid, alive1, alive2, alpha)
        removed = np.zeros((3, n), dtype=bool)
        removed[layer[:k], node[:k]] = True
        # block = nodes present initially and not removed in the best prefix
        present = np.zeros((3, n), dtype=bool)
        present[0, src_of[alive1]] = True; present[1, am_idx[alive1]] = True
        present[1, src_of[alive2]] = True; present[2, am_idx[alive2]] = True
        blk = present & ~removed
        if not blk[1].any():
            break
        e1 = alive1 & blk[0, src_of] & blk[1, am_idx]      # A->M edges in block
        e2 = alive2 & blk[1, src_of] & blk[2, am_idx]      # M->C edges in block
        hit = e1 | e2
        edge_score[hit & (edge_score == 0)] = n_blocks - b
        alive1 &= ~e1; alive2 &= ~e2
    pair = pl.DataFrame({"src": src_of.astype(np.int32), "dst": am_idx.astype(np.int32), "fs": edge_score})
    return df.select("src", "dst").join(pair, on=["src", "dst"], how="left", maintain_order="left")["fs"].fill_null(0).to_numpy()
