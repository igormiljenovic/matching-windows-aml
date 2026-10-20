import numpy as np

from nna.eval.bootstrap import cluster_weights, paired_bootstrap


def test_cluster_weights_keep_clusters_together():
    clusters = np.array([0, 0, 1, 1, 2])
    W = cluster_weights(clusters, 50, seed=1)
    assert np.all(W[:, 0] == W[:, 1]) and np.all(W[:, 2] == W[:, 3])
    assert np.allclose(W.sum(1) / len(np.unique(clusters)), W.sum(1) / 3)


def test_paired_bootstrap_detects_clear_difference():
    rng = np.random.default_rng(0)
    y = (rng.random(4000) < 0.05).astype(int)
    good = y + rng.normal(0, 0.5, len(y)); bad = rng.normal(0, 1, len(y))
    res = paired_bootstrap(y, {"good": good, "bad": bad}, np.arange(len(y)) // 4, n_boot=50)
    d = res["diffs"]["good - bad"]
    assert d["significant"] and d["ci"][0] > 0
