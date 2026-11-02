"""Second stage of the v4 candidate (docs/PLAN_v4.md, section 5): candidates -> cases -> case statistic.

Stage 1 is any transaction score. For every day the top share rho of its rows become candidates, and a candidate's
within-day rank u (rank / rows of the day) is kept. Time is cut into consecutive windows of H days. In each window the
candidates are linked through accounts they share: connected components on accounts, except that a hub (an account with
more than `hub` distinct partners in all traffic of the window) links nothing, although its transactions stay candidates
and join the component of their other account. A case is one component, with the truncated product statistic
    T = sum_i -log(u_i / rho)   (Zaykin et al., Genet. Epidemiol. 2002, on within-day ranks instead of p-values).
Ranks do not depend on the calibration of stage 1, so floods of small p-values on a disturbed day do not change T.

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


def link(src: np.ndarray, dst: np.ndarray, is_hub: np.ndarray, n_acc: int) -> np.ndarray:
    """Case id per candidate row: components on the accounts, with hubs linking nothing. A row between two hubs is
    a case of its own. Ids are consecutive from 0."""
    free = ~is_hub[src] & ~is_hub[dst]
    g = coo_matrix((np.ones(int(free.sum()), dtype=np.int8), (src[free], dst[free])), shape=(n_acc, n_acc))
    _, comp = connected_components(g, directed=False)
    case = np.where(~is_hub[src], comp[src], np.where(~is_hub[dst], comp[dst], -1)).astype(np.int64)
    alone = case < 0
    case[alone] = comp.max() + 1 + np.arange(int(alone.sum()))
    return np.unique(case, return_inverse=True)[1]


def statistic(case: np.ndarray, u: np.ndarray, rho: float = RHO) -> np.ndarray:
    """Truncated product statistic per case id."""
    return np.bincount(case, weights=-np.log(np.maximum(u, 1e-300) / rho))


def windows(day: np.ndarray, first_day: int, window_days: int = WINDOW_DAYS) -> np.ndarray:
    return (day - first_day) // window_days


def build_cases(day: np.ndarray, src: np.ndarray, dst: np.ndarray, score: np.ndarray, n_acc: int, first_day: int,
                *, rho: float = RHO, hub: int = HUB, window_days: int = WINDOW_DAYS) -> dict:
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
