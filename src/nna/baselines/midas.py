"""MIDAS and MIDAS-R (Bhatia et al., AAAI 2020; TKDD 2022) for edge streams.

Faithful re-implementation with count-min sketches. For an edge (u, v) arriving in tick t
with current-tick count a and total count s, the anomaly score is the chi-squared statistic

    X^2 = (a - s/t)^2 * t^2 / (s * (t - 1)).

MIDAS-R additionally decays current counts by factor alpha at each new tick and takes the
maximum of the edge, source-node and destination-node scores.
"""
from __future__ import annotations

import numpy as np
from numba import njit

_PRIMES = np.array([1000003, 1000033, 1000037, 1000039, 1000081, 1000099], dtype=np.int64)


@njit(cache=True)
def _h(x, r, width, seeds):
    return ((x * seeds[r, 0] + seeds[r, 1]) % 2147483647) % width


@njit(cache=True)
def _chi(a, s, t):
    if s == 0.0 or t <= 1:
        return 0.0
    return (a - s / t) ** 2 * t * t / (s * (t - 1))


@njit(cache=True)
def _run(src, dst, tick, rows, width, alpha, relational, seeds):
    n = len(src)
    out = np.zeros(n)
    cur_e = np.zeros((rows, width)); tot_e = np.zeros((rows, width))
    cur_s = np.zeros((rows, width)); tot_s = np.zeros((rows, width))
    cur_d = np.zeros((rows, width)); tot_d = np.zeros((rows, width))
    last = tick[0] if n > 0 else 0
    for i in range(n):
        t = tick[i]
        if t != last:
            if relational:
                cur_e *= alpha; cur_s *= alpha; cur_d *= alpha
            else:
                cur_e[:] = 0.0
            last = t
        u = src[i]; v = dst[i]
        eid = u * 1000003 + v
        ae = 1e300; se = 1e300; asr = 1e300; ss = 1e300; ad = 1e300; sd = 1e300
        for r in range(rows):
            he = _h(eid, r, width, seeds); hu = _h(u, r, width, seeds); hv = _h(v, r, width, seeds)
            cur_e[r, he] += 1; tot_e[r, he] += 1
            ae = min(ae, cur_e[r, he]); se = min(se, tot_e[r, he])
            if relational:
                cur_s[r, hu] += 1; tot_s[r, hu] += 1
                cur_d[r, hv] += 1; tot_d[r, hv] += 1
                asr = min(asr, cur_s[r, hu]); ss = min(ss, tot_s[r, hu])
                ad = min(ad, cur_d[r, hv]); sd = min(sd, tot_d[r, hv])
        tt = t + 1  # ticks are 0-based; MIDAS uses 1-based time
        sc = _chi(ae, se, tt)
        if relational:
            sc = max(sc, _chi(asr, ss, tt), _chi(ad, sd, tt))
        out[i] = sc
    return out


def midas(src: np.ndarray, dst: np.ndarray, tick: np.ndarray, *, relational: bool = True,
          alpha: float = 0.6, rows: int = 2, width: int = 1 << 20, seed: int = 0) -> np.ndarray:
    """Score a time-sorted edge stream. `tick` must be non-decreasing integers."""
    if np.any(np.diff(tick) < 0):
        raise ValueError("stream must be sorted by tick")
    rng = np.random.default_rng(seed)
    seeds = rng.integers(1, 2147483646, size=(rows, 2)).astype(np.int64)
    return _run(src.astype(np.int64), dst.astype(np.int64), tick.astype(np.int64),
                rows, width, alpha, relational, seeds)
