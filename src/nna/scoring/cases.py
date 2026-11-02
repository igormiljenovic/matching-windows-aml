"""Second stage of the v4 candidate (docs/PLAN_v4.md, section 5): candidates -> cases -> case statistic.

Stage 1 is any transaction score. For every day the top share rho of its rows become candidates, and a candidate's
within-day rank u (rank / rows of the day) is kept. Time is cut into consecutive windows of H days. In each window the
candidates are linked through accounts they share: connected components on accounts, except that a hub (an account with
more than `hub` distinct partners in all traffic of the window) links nothing, although its transactions stay candidates
and join the component of their other account. A case is one component, with the truncated product statistic
    T = sum_i -log(u_i / rho)   (Zaykin et al., Genet. Epidemiol. 2002, on within-day ranks instead of p-values).
Ranks do not depend on the calibration of stage 1, so floods of small p-values on a disturbed day do not change T.
T grows with the number of candidates, so it can favour very active accounts. The alternative, the Berk-Jones statistic
as used for connected subgraphs by Chen and Neill (KDD 2014), looks at the share of candidates in the activity of the case:
    BJ = N * KL(N_c / N, rho) if N_c / N > rho, else 0,
with N the rows of all traffic in the window at the non-hub accounts of the case and N_c those that are candidates.

This module holds the prototype without labels and without calibration; labels are used only by the callers.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

RHO = 0.01
HUB = 50
WINDOW_DAYS = 5


def screen(day: np.ndarray, score: np.ndarray, rho: float = RHO) -> tuple[np.ndarray, np.ndarray]:
    """Boolean candidate mask and within-day rank share u for every row (1 / n_d is the top row of a day)."""
    score = np.nan_to_num(np.asarray(score, dtype=np.float64), nan=-np.inf, posinf=1e300)
    # stable order inside a day: equal scores keep the order of the stream
    order = np.lexsort((np.arange(len(day)), -score, day))
    d_sorted = day[order]
    starts = np.r_[0, np.nonzero(np.diff(d_sorted))[0] + 1]
    ends = np.r_[starts[1:], len(day)]
    u = np.empty(len(day), dtype=np.float64)
    mask = np.zeros(len(day), dtype=bool)
    for a, b in zip(starts, ends):
        n = b - a
        idx = order[a:b]
        u[idx] = (np.arange(n) + 1.0) / n
        mask[idx[:max(1, int(round(rho * n)))]] = True
    return mask, u


def hub_accounts(src: np.ndarray, dst: np.ndarray, n_acc: int, hub: int = HUB) -> np.ndarray:
    """Boolean per account: more than `hub` distinct partners in the given rows, in either direction."""
    a = np.r_[src, dst].astype(np.int64)
    b = np.r_[dst, src].astype(np.int64)
    pairs = np.unique(a * n_acc + b)
    return np.bincount(pairs // n_acc, minlength=n_acc) > hub


def components(src: np.ndarray, dst: np.ndarray, is_hub: np.ndarray, n_acc: int) -> np.ndarray:
    """Component label per account from the candidate rows; hubs link nothing."""
    free = ~is_hub[src] & ~is_hub[dst]
    g = coo_matrix((np.ones(int(free.sum()), dtype=np.int8), (src[free], dst[free])), shape=(n_acc, n_acc))
    return connected_components(g, directed=False)[1]


def link(src: np.ndarray, dst: np.ndarray, is_hub: np.ndarray, n_acc: int) -> np.ndarray:
    """Case id per candidate row: components on the accounts, with hubs linking nothing. A row between two hubs is
    a case of its own. Ids are consecutive from 0."""
    comp = components(src, dst, is_hub, n_acc)
    case = np.where(~is_hub[src], comp[src], np.where(~is_hub[dst], comp[dst], -1)).astype(np.int64)
    alone = case < 0
    case[alone] = comp.max() + 1 + np.arange(int(alone.sum()))
    return np.unique(case, return_inverse=True)[1]


def statistic(case: np.ndarray, u: np.ndarray, rho: float = RHO) -> np.ndarray:
    """Truncated product statistic per case id."""
    return np.bincount(case, weights=-np.log(np.maximum(u, 1e-300) / rho))


def berk_jones(n_c: np.ndarray, n: np.ndarray, rho: float = RHO) -> np.ndarray:
    """Berk-Jones statistic of n_c candidates among n rows; 0 when the share does not exceed rho."""
    a = np.clip(n_c / np.maximum(n, 1), 0.0, 1.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.where(a > 0, a * np.log(a / rho), 0.0) + np.where(a < 1, (1 - a) * np.log((1 - a) / (1 - rho)), 0.0)
    return np.where(a > rho, n * k, 0.0)


def case_activity(rows_src: np.ndarray, rows_dst: np.ndarray, cand_src: np.ndarray, cand_dst: np.ndarray, is_hub: np.ndarray, n_acc: int) -> tuple[np.ndarray, np.ndarray]:
    """(candidate incidences, all incidences) per case id, counted at the non-hub accounts of each case."""
    comp = components(cand_src, cand_dst, is_hub, n_acc)
    case = np.where(~is_hub[cand_src], comp[cand_src], np.where(~is_hub[cand_dst], comp[cand_dst], -1)).astype(np.int64)
    alone = case < 0
    case[alone] = comp.max() + 1 + np.arange(int(alone.sum()))
    labels, inv = np.unique(case, return_inverse=True)
    m = len(labels)
    # account -> case id; accounts in no case and hubs get -1
    acc_case = np.full(n_acc, -1, dtype=np.int64)
    known = np.isin(comp, labels)
    acc_case[known] = np.searchsorted(labels, comp[known])
    acc_case[is_hub] = -1
    def incidences(a: np.ndarray) -> np.ndarray:
        c = acc_case[a]
        return np.bincount(c[c >= 0], minlength=m)
    n_all = incidences(rows_src) + incidences(rows_dst)
    n_c = incidences(cand_src) + incidences(cand_dst)
    return n_c.astype(np.float64), n_all.astype(np.float64)


def windows(day: np.ndarray, first_day: int, window_days: int = WINDOW_DAYS) -> np.ndarray:
    return (day - first_day) // window_days


def build_cases(day: np.ndarray, src: np.ndarray, dst: np.ndarray, score: np.ndarray, n_acc: int, first_day: int,
                *, rho: float = RHO, hub: int = HUB, window_days: int = WINDOW_DAYS, stat: str = "tpm") -> dict:
    """All stages for one period. Returns, for every row: candidate mask, u, case id (-1 outside the candidates) and
    the T of its case (-inf outside); per case: T, number of rows, window. Case ids are unique across windows."""
    mask, u = screen(day, score, rho)
    win = windows(day, first_day, window_days)
    case = np.full(len(day), -1, dtype=np.int64)
    t_row = np.full(len(day), -np.inf)
    t_case, n_case, w_case, hubs_per_window = [], [], [], []
    offset = 0
    for w in np.unique(win):
        all_rows = win == w
        is_hub = hub_accounts(src[all_rows], dst[all_rows], n_acc, hub)
        hubs_per_window.append(int(is_hub.sum()))
        rows = np.nonzero(all_rows & mask)[0]
        if len(rows) == 0:
            continue
        c = link(src[rows], dst[rows], is_hub, n_acc)
        if stat == "bj":
            n_c, n_all = case_activity(src[all_rows], dst[all_rows], src[rows], dst[rows], is_hub, n_acc)
            t = berk_jones(n_c, n_all, rho)
        else:
            t = statistic(c, u[rows], rho)
        case[rows] = c + offset
        t_row[rows] = t[c]
        t_case.append(t)
        n_case.append(np.bincount(c))
        w_case.append(np.full(len(t), w))
        offset += len(t)
    return {"mask": mask, "u": u, "case": case, "t_row": t_row, "t_case": np.concatenate(t_case), "n_case": np.concatenate(n_case),
            "w_case": np.concatenate(w_case), "hubs_per_window": hubs_per_window}


def rerank(t_row: np.ndarray, score: np.ndarray) -> np.ndarray:
    """Positions in the final list (0 = first): candidates by the T of their case, within a case and among the
    remaining rows by the stage 1 score; equal values keep the order of the stream."""
    score = np.nan_to_num(np.asarray(score, dtype=np.float64), nan=-np.inf, posinf=1e300)
    order = np.lexsort((np.arange(len(score)), -score, -t_row))
    pos = np.empty(len(score), dtype=np.int64)
    pos[order] = np.arange(len(score))
    return pos
