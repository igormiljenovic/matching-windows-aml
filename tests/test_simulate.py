import numpy as np
import polars as pl

from nna.models.simulate import simulate_stream


def _stream(n=20000, n_acc=300, seed=0):
    rng = np.random.default_rng(seed)
    src = rng.integers(0, n_acc, n)
    return pl.DataFrame({
        "t": np.arange(n, dtype=np.int64), "src": src.astype(np.int32), "dst": ((src + 1) % n_acc).astype(np.int32),
        "amount_usd": np.ones(n), "fmt": pl.Series(["ACH"] * n, dtype=pl.Categorical),
    }), n_acc


def test_simulated_novelty_rate_matches_crp():
    df, n_acc = _stream()
    region = (np.arange(n_acc) % 4).astype(np.int32)
    alpha = 2.0
    sim = simulate_stream(df, region, alpha=alpha, kappa=10, beta=0.5, fmt_mu={"ACH": 5.0},
                          fmt_sigma={"ACH": 1.0}, seed=1)
    assert (sim["src"] != sim["dst"]).all()
    # expected number of distinct counterparties under the CRP: sum_i alpha / (i + alpha) per sender
    n_per = sim.group_by("src").agg(pl.len().alias("n"), pl.col("dst").n_unique().alias("k"))
    exp_k = np.array([np.sum(alpha / (np.arange(n) + alpha)) for n in n_per["n"]])
    ratio = n_per["k"].sum() / exp_k.sum()
    # a few draws of the "new" branch land on an old partner, so k is slightly below expectation
    assert 0.85 < ratio < 1.02


def test_simulated_amounts_lognormal():
    df, n_acc = _stream(5000)
    region = np.zeros(n_acc, dtype=np.int32)
    sim = simulate_stream(df, region, alpha=1.0, kappa=10, beta=0.5, fmt_mu={"ACH": 5.0},
                          fmt_sigma={"ACH": 1.0}, seed=2)
    la = np.log(sim["amount_usd"].to_numpy())
    assert abs(la.mean() - 5.0) < 0.05 and abs(la.std() - 1.0) < 0.05
