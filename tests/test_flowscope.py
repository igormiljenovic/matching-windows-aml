import numpy as np
import polars as pl

from nna.baselines.flowscope import flowscope


def test_flowscope_finds_planted_pass_through_block():
    rng = np.random.default_rng(0)
    n = 400
    # background: random transfers with random amounts
    s = rng.integers(0, n, 3000); d = rng.integers(0, n, 3000); a = rng.lognormal(5, 1, 3000)
    # planted layering: sources 0-4 -> mules 10-14 -> sinks 20-24, balanced large flows
    ps, pd, pa = [], [], []
    for src in range(5):
        for m in range(10, 15):
            ps.append(src); pd.append(m); pa.append(5000.0)
    for m in range(10, 15):
        for dst in range(20, 25):
            ps.append(m); pd.append(dst); pa.append(4900.0)
    df = pl.DataFrame({"src": np.concatenate([s, ps]).astype(np.int32), "dst": np.concatenate([d, pd]).astype(np.int32),
                       "amount_usd": np.concatenate([a, pa])}).filter(pl.col("src") != pl.col("dst"))
    sc = flowscope(df, n, n_blocks=1)
    planted = df.with_columns(pl.Series("sc", sc)).filter(pl.col("src").is_in(list(range(5)) + list(range(10, 15)))
                                                          & pl.col("dst").is_in(list(range(10, 15)) + list(range(20, 25))))
    assert planted["sc"].mean() > 0.9
    assert (sc > 0).mean() < 0.2
