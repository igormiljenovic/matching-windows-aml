"""The temporal graph and weights of nna.baselines.fastman on the example of the FaSTMAN notebook."""
import numpy as np

from nna.baselines.fastman import fastman_scores, temporal_edges, weights

DAY = 1440
# id, source, target, day (fractional), amount: the ten transactions of the authors' example, accounts A..M -> 0..
ROWS = [("A", "B", 0.52, 100), ("B", "D", 1.94, 800), ("A", "B", 2.07, 50), ("B", "C", 3.38, 150),
        ("D", "E", 4.33, 900), ("E", "A", 4.93, 600), ("A", "K", 5.04, 2500), ("D", "L", 7.47, 3000),
        ("E", "L", 8.40, 10), ("L", "M", 9.55, 90)]


def example():
    names = sorted({a for r in ROWS for a in r[:2]})
    idx = {a: i for i, a in enumerate(names)}
    t = np.array([int(r[2] * DAY) for r in ROWS], dtype=np.int64)
    src = np.array([idx[r[0]] for r in ROWS], dtype=np.int64)
    dst = np.array([idx[r[1]] for r in ROWS], dtype=np.int64)
    x = np.array([r[3] for r in ROWS], dtype=np.float64)
    return t, src, dst, x, len(names)


def test_edges_respect_the_window():
    t, src, dst, x, n = example()
    es, ed = temporal_edges(t, src, dst, n, 3 * DAY)
    got = sorted(zip(es.tolist(), ed.tolist()))
    # B receives at 0.52 and 2.07; B sends at 1.94 (only the first precedes it) and 3.38 (both, within 3 days)
    assert (0, 1) in got and (0, 3) in got and (2, 3) in got and (2, 1) not in got
    for s, d in got:
        assert dst[s] == src[d] and t[s] < t[d] < t[s] + 3 * DAY
    es2, _ = temporal_edges(t, src, dst, n, 1 * DAY)
    assert len(es2) < len(es)


def test_weights_in_unit_interval_and_scores():
    t, src, dst, x, n = example()
    es, ed = temporal_edges(t, src, dst, n, 3 * DAY)
    _, pair = np.unique(src * n + dst, return_inverse=True)
    w = weights(t, pair, es, ed)
    assert np.all((w > 0) & (w <= 1))
    out = fastman_scores(t, src, dst, x, n, window=3 * DAY)
    assert out["score"].shape == (len(t),) and np.all(out["score"] >= 0)
    assert out["score"].max() >= 2  # some community holds a chain of at least two transactions
