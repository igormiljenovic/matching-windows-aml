"""Balanced states and window counts of nna.baselines.monlad."""
import numpy as np

from nna.baselines.monlad import DAY, balanced_events, monlad_w_scores


def test_pass_through_completes_one_balanced_state():
    # A -> B 100, B -> C 100: B goes up, then down near its minimum
    src = np.array([0, 1]); dst = np.array([1, 2]); x = np.array([100.0, 100.0])
    ev_i, ev_a = balanced_events(src, dst, x, 3, 50.0, 10.0)
    assert ev_i.tolist() == [1] and ev_a.tolist() == [1]
    # keeping most of the money is not a balanced state
    ev_i, _ = balanced_events(src, dst, np.array([100.0, 30.0]), 3, 50.0, 10.0)
    assert len(ev_i) == 0


def test_window_counts_cycles_within_the_window():
    # B passes money through three times, one day apart
    rows = []
    for k in range(3):
        rows += [(k * DAY + 10, 0, 1, 100.0), (k * DAY + 20, 1, 2, 100.0)]
    t = np.array([r[0] for r in rows]); src = np.array([r[1] for r in rows]); dst = np.array([r[2] for r in rows])
    x = np.array([r[3] for r in rows])
    short = monlad_w_scores(t, src, dst, x, 3, window=1 * DAY, delta=50.0, eps=10.0)["score"]
    long = monlad_w_scores(t, src, dst, x, 3, window=3 * DAY, delta=50.0, eps=10.0)["score"]
    assert short.max() == 1 and long.max() == 3
