"""Sampling synthetic transaction streams from the nested null model (the "ensemble").

The observed stream fixes who sends, when, and with which payment format. Everything the
detector tests is resampled sequentially from the fitted null:

  counterparty  repeat an earlier counterparty of u with probability n_u / (n_u + alpha), chosen
                proportionally to past pair counts (implemented by copying the counterparty of a
                uniformly chosen earlier transaction of u, the Chinese-restaurant trick); otherwise
                region B ~ P(B | A) (Dirichlet-smoothed flow shares with a gravity prior) and
                v ~ P(v | B) proportional to in-activity + beta (copy the receiver of a uniformly
                chosen earlier transaction into B, or a uniform member of B);
  amount        log-amount ~ Normal(mu_fmt, sigma_fmt), independent of everything else.

Running the unchanged detector on such streams yields the null distribution of every score,
free of laundering contamination; the observed stream is then compared against this ensemble.
"""
from __future__ import annotations

import numpy as np
import polars as pl
from numba import njit


@njit(cache=True)
def _fw_add(tree, i, delta):
    i += 1
    while i < len(tree):
        tree[i] += delta
        i += i & (-i)


@njit(cache=True)
def _fw_prefix(tree, i):
    """Sum of positions [0, i)."""
    s = 0
    while i > 0:
        s += tree[i]
        i -= i & (-i)
    return s


@njit(cache=True)
def _fw_find(tree, target, log):
    """Smallest position p with prefix(p + 1) >= target (target >= 1)."""
    pos = 0
    step = log
    while step > 0:
        nxt = pos + step
        if nxt < len(tree) and tree[nxt] < target:
            pos = nxt
            target -= tree[nxt]
        step >>= 1
    return pos


@njit(cache=True)
def _set_insert(table, key):
    """Open-addressing hash set of positive int64 keys; returns True if the key was new."""
    mask = len(table) - 1
    h = (key * 0x9E3779B97F4A7C15) & mask
    while True:
        k = table[h]
        if k == 0:
            table[h] = key
            return True
        if k == key:
            return False
        h = (h + 1) & mask


@njit(cache=True)
def _simulate(src, fmt, region, members, member_off, pos_of, out_off, n_regions, alpha, kappa, beta,
              mu, sigma, seed, table_bits):
    np.random.seed(seed)
    n = len(src)
    dst = np.empty(n, dtype=np.int64)
    amount = np.empty(n)
    n_acc = len(region)
    out_pos = np.zeros(n_acc, dtype=np.int64)          # number of earlier out-transactions per account
    out_slots = np.empty(n, dtype=np.int64)            # CSR by sender: indices of its transactions
    in_count = np.zeros(n_regions, dtype=np.int64)     # earlier transactions into each region
    # Fenwick tree over accounts in region order: in-activity of each account; sampling an account
    # proportionally to it is the same as copying the receiver of a uniformly chosen earlier
    # transaction into the region
    tree = np.zeros(n_acc + 1, dtype=np.int64)
    log = 1
    while log * 2 <= n_acc:
        log *= 2
    pairs = np.zeros(1 << table_bits, dtype=np.int64)
    c_ab = np.zeros((n_regions, n_regions))
    c_a = np.zeros(n_regions)
    c_b_in = np.zeros(n_regions)
    new_total = 0.0
    size_b = member_off[1:] - member_off[:-1]
    probs = np.empty(n_regions)
    for i in range(n):
        u = src[i]; A = region[u]; nu = out_pos[u]
        v = -1
        for _try in range(20):
            if nu > 0 and np.random.random() < nu / (nu + alpha[i]):
                j = out_slots[out_off[u] + np.random.randint(nu)]
                v = dst[j]
            else:
                tot = 0.0
                for b in range(n_regions):
                    g = (c_b_in[b] + 1.0) / (new_total + n_regions)
                    probs[b] = (c_ab[A, b] + kappa * g) / (c_a[A] + kappa)
                    tot += probs[b]
                r = np.random.random() * tot; B = 0; acc = probs[0]
                while acc < r and B < n_regions - 1:
                    B += 1; acc += probs[B]
                ib = in_count[B]
                if np.random.random() < ib / (ib + beta * size_b[B]):
                    base = _fw_prefix(tree, member_off[B])
                    p = _fw_find(tree, base + np.random.randint(ib) + 1, log)
                    v = members[p]
                else:
                    v = members[member_off[B] + np.random.randint(size_b[B])]
            if v != u:
                break
        dst[i] = v
        if _set_insert(pairs, u * n_acc + v + 1):
            B = region[v]
            c_ab[A, B] += 1.0; c_a[A] += 1.0; c_b_in[B] += 1.0; new_total += 1.0
        Bv = region[v]
        _fw_add(tree, pos_of[v], 1)
        in_count[Bv] += 1
        out_slots[out_off[u] + nu] = i
        out_pos[u] = nu + 1
        amount[i] = np.exp(mu[fmt[i]] + sigma[fmt[i]] * np.random.standard_normal())
    return dst, amount


def simulate_stream(df: pl.DataFrame, region: np.ndarray, *, alpha: float | np.ndarray, kappa: float, beta: float,
                    fmt_mu: dict[str, float], fmt_sigma: dict[str, float], seed: int) -> pl.DataFrame:
    """Return a copy of df (time-sorted, no self-loops) with dst and amount_usd resampled from the null."""
    src = df["src"].to_numpy().astype(np.int64)
    fmt_codes = df["fmt"].cast(pl.Utf8)
    cats = sorted(fmt_mu)
    code = {c: i for i, c in enumerate(cats)}
    fmt = fmt_codes.replace_strict(code, return_dtype=pl.Int64).to_numpy()
    mu = np.array([fmt_mu[c] for c in cats]); sigma = np.array([fmt_sigma[c] for c in cats])
    n_regions = int(region.max()) + 1
    order = np.argsort(region, kind="stable")
    members = order.astype(np.int64)
    pos_of = np.empty(len(region), dtype=np.int64); pos_of[members] = np.arange(len(region))
    member_off = np.concatenate([[0], np.cumsum(np.bincount(region, minlength=n_regions))]).astype(np.int64)
    out_off = np.concatenate([[0], np.cumsum(np.bincount(src, minlength=len(region)))]).astype(np.int64)
    if np.ndim(alpha) == 0:
        alpha_arr = np.full(len(src), float(alpha))
    else:  # per-day alpha (online null): index by the transaction's day
        day = (df["t"] // 1440).to_numpy()
        alpha_arr = np.asarray(alpha, dtype=np.float64)[np.minimum(day, len(alpha) - 1)]
    table_bits = max(10, int(np.ceil(np.log2(2 * len(src) + 1))))  # pair set at load factor <= 0.5
    dst, amount = _simulate(src, fmt, region.astype(np.int64), members, member_off, pos_of, out_off, n_regions,
                            alpha_arr, float(kappa), float(beta), mu, sigma, int(seed), table_bits)
    return df.with_columns(pl.Series("dst", dst.astype(np.int32)), pl.Series("amount_usd", amount),
                           pl.lit(0, dtype=pl.Int8).alias("label"), pl.lit(None, dtype=pl.Categorical).alias("pattern"),
                           pl.lit(-1, dtype=pl.Int32).alias("attempt"))
