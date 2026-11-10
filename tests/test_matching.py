import numpy as np

from nna.baselines.matching import match_scores


def test_pass_through_is_matched_and_inherited():
    # 0 -> 1 pays 100, then 1 -> 2 forwards 100 one hour later; 3 -> 4 is unrelated
    t = np.array([0, 60, 120]); src = np.array([0, 1, 3]); dst = np.array([1, 2, 4]); amt = np.array([100.0, 100.0, 50.0])
    s = match_scores(t, src, dst, amt, 5, window=48 * 60)
    assert s["match"][0] == s["match"][1] > 0.99      # outflow and the inflow it explains share the score
    assert s["match"][2] == 0.0                       # no candidate inflow


def test_window_and_candidate_count():
    # the forward comes after the window: no match
    s = match_scores(np.array([0, 3000]), np.array([0, 1]), np.array([1, 2]), np.array([100.0, 100.0]), 3, window=48 * 60)
    assert (s["match"] == 0).all()
    # two inflows, the outflow matches one of them at 10%: match_m is lower than match because of the second candidate
    t = np.array([0, 10, 20]); src = np.array([0, 3, 1]); dst = np.array([1, 1, 2]); amt = np.array([100.0, 500.0, 110.0])
    s = match_scores(t, src, dst, amt, 4, window=48 * 60)
    d = abs(np.log(110.0) - np.log(100.0))
    assert np.isclose(s["match"][2], 1 / (1 + d)) and np.isclose(s["match_m"][2], 1 / (1 + 2 * d))
    assert s["match"][1] == 0.0                       # the unmatched inflow keeps 0


def test_no_amounts():
    s = match_scores(np.array([0, 1]), np.array([0, 1]), np.array([1, 2]), np.array([np.nan, np.nan]), 3, window=60)
    assert (s["match"] == 0).all() and (s["match_m"] == 0).all()
