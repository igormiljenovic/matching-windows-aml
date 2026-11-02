import numpy as np

from nna.scoring.cases import berk_jones, build_cases, case_activity, hub_accounts, link, rerank, screen, statistic


def test_screen_is_per_day_and_ranks_within_the_day():
    day = np.array([0, 0, 0, 0, 1, 1])
    score = np.array([1.0, 4.0, 3.0, 2.0, 5.0, 6.0])
    mask, u = screen(day, score, rho=0.5)
    assert mask.tolist() == [False, True, True, False, False, True]
    assert u.tolist() == [1.0, 0.25, 0.5, 0.75, 1.0, 0.5]


def test_screen_treats_nan_as_the_lowest_score_and_keeps_stream_order_for_ties():
    day = np.zeros(4, dtype=int)
    mask, u = screen(day, np.array([np.nan, 1.0, 1.0, 0.0]), rho=0.25)
    assert mask.tolist() == [False, True, False, False]
    assert u.tolist() == [1.0, 0.25, 0.5, 0.75]


def test_hub_counts_distinct_partners_in_both_directions():
    src = np.array([0, 0, 1, 2, 0])
    dst = np.array([1, 2, 0, 0, 1])
    assert hub_accounts(src, dst, 3, hub=1).tolist() == [True, False, False]
    assert not hub_accounts(src, dst, 3, hub=2).any()


def test_link_joins_shared_accounts_but_not_through_a_hub():
    # 0-1-2 is one chain; 3 is a hub reached by 4 and 5, which must stay apart; 3 -> 6 where 6 is also a hub is alone
    is_hub = np.zeros(7, dtype=bool)
    is_hub[[3, 6]] = True
    src = np.array([0, 1, 4, 5, 3])
    dst = np.array([1, 2, 3, 3, 6])
    case = link(src, dst, is_hub, 7)
    assert case[0] == case[1]
    assert len({case[0], case[2], case[3], case[4]}) == 4


def test_statistic_sums_the_truncated_log():
    t = statistic(np.array([0, 0, 1]), np.array([0.01, 0.001, 0.005]), rho=0.01)
    assert np.isclose(t[0], np.log(10.0))
    assert np.isclose(t[1], np.log(2.0))


def test_build_cases_keeps_windows_apart_and_uses_all_traffic_for_hubs():
    # the same two rows on day 0 and day 5 must be two cases, since windows are 5 days long
    day = np.array([0, 0, 5, 5])
    src = np.array([0, 2, 0, 2])
    dst = np.array([1, 3, 1, 3])
    r = build_cases(day, src, dst, np.array([2.0, 1.0, 2.0, 1.0]), 4, first_day=0, rho=0.5, hub=50, window_days=5)
    assert r["mask"].tolist() == [True, False, True, False]
    assert r["case"][0] != r["case"][2]
    assert r["case"][1] == -1 and r["t_row"][1] == -np.inf
    assert len(r["t_case"]) == 2 and r["w_case"].tolist() == [0, 1]


def test_rerank_puts_candidates_first_by_case_then_the_rest_by_score():
    t_row = np.array([1.0, 3.0, 3.0, -np.inf, -np.inf])
    score = np.array([9.0, 1.0, 2.0, 8.0, 7.0])
    assert rerank(t_row, score).tolist() == [2, 1, 0, 3, 4]


def test_berk_jones_rewards_the_share_not_the_number():
    rho = 0.01
    dense = berk_jones(np.array([5.0]), np.array([6.0]), rho)[0]
    sparse = berk_jones(np.array([5.0]), np.array([400.0]), rho)[0]
    assert dense > 4 * sparse > 0
    assert berk_jones(np.array([1.0]), np.array([1000.0]), rho)[0] == 0.0  # at the expected share there is no evidence
    assert np.isclose(berk_jones(np.array([3.0]), np.array([3.0]), rho)[0], 3 * np.log(1 / rho))


def test_case_activity_counts_all_rows_at_the_accounts_of_the_case():
    # case {0, 1} has one candidate row; accounts 0 and 1 also have other traffic; hub 5 is not counted; case {2, 3} is apart
    is_hub = np.zeros(6, dtype=bool)
    is_hub[5] = True
    all_src = np.array([0, 0, 1, 2, 5])
    all_dst = np.array([1, 4, 5, 3, 3])
    n_c, n_all = case_activity(all_src, all_dst, np.array([0, 2]), np.array([1, 3]), is_hub, 6)
    assert n_c.tolist() == [2.0, 2.0]
    assert sorted(n_all.tolist()) == [3.0, 4.0]


def test_build_cases_with_the_berk_jones_statistic_prefers_quiet_accounts():
    # accounts 0-1: one candidate and nothing else; accounts 2-3: one candidate among many quiet rows of account 2
    day = np.zeros(202, dtype=int)
    src = np.r_[0, 2, np.full(200, 2)]
    dst = np.r_[1, 3, np.arange(4, 204)]
    score = np.r_[2.0, 1.9, np.zeros(200)]
    r = build_cases(day, src, dst, score, 204, first_day=0, rho=0.01, hub=500, window_days=5, stat="bj")
    assert r["t_row"][0] > r["t_row"][1] >= 0

