"""MonLAD-W: money-laundering agent detection with a sliding time window (Sun et al., WSDM 2022).

Reimplemented from the paper (Algorithm 1, MonLAD, and Algorithm 3 in its supplement, MonLAD-W); the authors' public code
holds only the cumulative MonLAD and has no license, so none of it is copied here.

MonLAD follows the residual (balance change) of every account through the stream. An account enters the "up" state when
its residual rises more than delta above its running minimum, and completes a *balanced state* when, while up, its
residual falls more than delta below its running maximum and returns to within epsilon of the minimum: money came in and
went out again. B(a) counts the balanced states of account a.

MonLAD-W counts them in sliding windows: windows of length `window` end at every day boundary (stride one day), and the
feature of an account is the largest number of balanced states it completes within one window (the paper uses the
maximum of the window series). A transaction scores the larger feature of its sender and receiver. No labels are used.
"""
from __future__ import annotations

import numpy as np
from numba import njit

DAY = 1440


@njit(cache=True)
def balanced_events(src, dst, amount, n_acc, delta, eps):
    """Index of the transaction at which each balanced state is completed, and the account that completes it."""
    remain = np.zeros(n_acc); mx = np.zeros(n_acc); mn = np.zeros(n_acc)
    state = np.zeros(n_acc, dtype=np.int8)  # 0 none, 1 up, -1 down
    ev_i = np.empty(len(src), dtype=np.int64); ev_a = np.empty(len(src), dtype=np.int64)
    k = 0
    for i in range(len(src)):
        u = src[i]; v = dst[i]; w = amount[i]
        remain[u] -= w; remain[v] += w
        # sender (outflow): possible switch to down, which completes a balanced state if it was up
        old = state[u]
        if (mx[u] - remain[u]) > delta and remain[u] <= mn[u] + eps:
            state[u] = -1
        if remain[u] > mx[u]:
            mx[u] = remain[u]
        if remain[u] < mn[u]:
            mn[u] = remain[u]
        if old == 1 and state[u] == -1:
            mn[u] = remain[u]
            ev_i[k] = i; ev_a[k] = u; k += 1
        # receiver (inflow): possible switch to up
        old = state[v]
        if (remain[v] - mn[v]) > delta:
            state[v] = 1
        if remain[v] > mx[v]:
            mx[v] = remain[v]
        if remain[v] < mn[v]:
            mn[v] = remain[v]
        if old == -1 and state[v] == 1:
            mx[v] = remain[v]
    return ev_i[:k], ev_a[:k]


@njit(cache=True)
def _window_max(times, accts, n_acc, window):
    """Per account, the largest number of its events in a window (end - window, end] with end on a day boundary."""
    best = np.zeros(n_acc, dtype=np.int64)
    n = len(times)
    lo = 0
    start = 0
    while start < n:  # events are grouped by account and sorted by time within an account
        a = accts[start]
        end_ = start
        while end_ < n and accts[end_] == a:
            end_ += 1
        lo = start
        for j in range(start, end_):
            e = ((times[j] + DAY - 1) // DAY) * DAY  # the first day boundary at or after the event
            # events of a in (e - window, e]: all events up to the last one <= e
            hi = j
            while hi + 1 < end_ and times[hi + 1] <= e:
                hi += 1
            while times[lo] <= e - window:
                lo += 1
            c = hi - lo + 1
            if c > best[a]:
                best[a] = c
        start = end_
    return best


def monlad_w_scores(t: np.ndarray, src: np.ndarray, dst: np.ndarray, amount: np.ndarray, n_acc: int, *, window: int,
                    delta: float, eps: float) -> dict[str, np.ndarray | float]:
    """Score per transaction of a time-sorted stream; t and window in minutes, delta and eps in amount units."""
    x = np.nan_to_num(amount.astype(np.float64), nan=0.0)
    ev_i, ev_a = balanced_events(src.astype(np.int64), dst.astype(np.int64), x, n_acc, float(delta), float(eps))
    order = np.lexsort((t[ev_i], ev_a))
    feat = _window_max(t[ev_i][order].astype(np.int64), ev_a[order], n_acc, int(window))
    score = np.maximum(feat[src], feat[dst]).astype(np.float64)
    return {"score": score, "events": float(len(ev_i)), "accounts_with_event": float((feat > 0).sum())}
