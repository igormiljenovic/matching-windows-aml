import numpy as np
import polars as pl

from nna.eval.protocol import Periods
from nna.pipeline import fit_null, nested_scores


def _stream(n=6000, n_acc=200, days=10, seed=0):
    rng = np.random.default_rng(seed)
    t = np.sort(rng.integers(0, days * 1440, n))
    src = rng.integers(0, n_acc, n); dst = (src + rng.integers(1, 5, n)) % n_acc
    return pl.DataFrame({"t": t, "src": src.astype(np.int32), "dst": dst.astype(np.int32),
                         "amount_usd": rng.lognormal(5, 1, n), "fmt": pl.Series(["ACH"] * n, dtype=pl.Categorical),
                         "label": np.zeros(n, dtype=np.int8)}), n_acc


def test_pipeline_runs_offline_and_online():
    df, n_acc = _stream()
    region = (np.arange(n_acc) % 4).astype(np.int32)
    p = Periods(4, 7, 10)
    for online in (False, True):
        fitted = fit_null(df, region, p, online=online)
        d = nested_scores(df, region, n_acc, fitted, window=2880)
        for c in ("cons", "chain", "fan_out", "fan_in", "s_choice"):
            x = d[c].to_numpy()
            assert np.isfinite(x).all() and (x >= 0).all()
