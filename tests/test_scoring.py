import numpy as np

from nna.baselines.midas import midas
from nna.eval.protocol import precision_at_k, recall_at_budget
from nna.scoring.conservation import pass_through_scores


def _stream(rows):
    t, s, d, a = map(np.array, zip(*rows))
    return t, s, d, a.astype(float)


def test_pass_through_flags_matched_hop_more_than_unmatched():
    # account 1 receives 1000 from 0, then forwards 990 to 2 (pass-through) and 37 to 3 (unrelated)
    t, s, d, a = _stream([(0, 0, 1, 1000.0), (60, 1, 2, 990.0), (120, 1, 3, 37.0)])
    mu = np.full(3, np.log(500.0)); sigma = np.full(3, 2.0)
    out, inn, _ = pass_through_scores(t, s, d, a, mu, sigma, 4, window=1440)
    assert out[1] > out[2] > 0
    assert inn[0] == out[1]          # inflow inherits the best matching outflow's score
    assert out[0] == 0               # no prior inflow into account 0


def test_pass_through_respects_window():
    t, s, d, a = _stream([(0, 0, 1, 1000.0), (5000, 1, 2, 1000.0)])
    out, _, _ = pass_through_scores(t, s, d, a, np.zeros(2), np.ones(2), 3, window=1440)
    assert out[1] == 0


def test_midas_burst_scores_higher():
    # steady edge once per tick, then a burst of 20 copies in tick 10
    src = np.array([0] * 10 + [0] * 20); dst = np.array([1] * 30)
    tick = np.array(list(range(10)) + [10] * 20)
    sc = midas(src, dst, tick, relational=False)
    assert sc[-1] > sc[9]


def test_ranking_metrics():
    y = np.array([0, 1, 0, 1, 0]); s = np.array([0.1, 0.9, 0.2, 0.8, 0.3])
    assert precision_at_k(y, s, 2) == 1.0
    assert recall_at_budget(y, s, 0.4) == 1.0


def test_conformal_ties_and_acat_truncation():
    from nna.scoring.combine import acat, conformal_p
    cal = np.zeros(1000)
    assert abs(conformal_p(cal, np.array([0.0]))[0] - 0.5) < 0.01
    # one strong component must not be cancelled by a non-informative one
    t = acat(np.array([[1e-6, 1.0]]))
    assert t[0] > 1e4
