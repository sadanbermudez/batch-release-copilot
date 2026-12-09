import numpy as np

from brc_discovery.splits import (cluster_by_similarity, group_folds, jaccard_matrix,
                                  pick_threshold, random_folds)

rng = np.random.default_rng(0)
AA = list("ACDEFGHIKLMNPQRSTVWY")


def _family(n_fam=12, per=8, length=60):
    seqs, fam = [], []
    for f in range(n_fam):
        base = rng.choice(AA, length)
        for _ in range(per):
            s = base.copy()
            idx = rng.choice(length, 3, replace=False)
            s[idx] = rng.choice(AA, 3)
            seqs.append("".join(s))
            fam.append(f)
    return seqs, np.array(fam)


def test_clusters_recover_families():
    seqs, fam = _family()
    cl = cluster_by_similarity(seqs, 0.5)
    assert len(np.unique(cl)) == 12
    for f in range(12):
        assert len(np.unique(cl[fam == f])) == 1


def test_no_cluster_in_both_train_and_test():
    seqs, _ = _family()
    cl = cluster_by_similarity(seqs, 0.5)
    folds = group_folds(cl, 5, seed=1)
    for f in range(5):
        te = folds == f
        assert te.any()
        assert not set(cl[te]) & set(cl[~te])


def test_random_split_does_leak_clusters():
    """Sanity: the random split is the leaky one, which is the point of the comparison."""
    seqs, _ = _family()
    cl = cluster_by_similarity(seqs, 0.5)
    folds = random_folds(len(cl), 5, 0)
    assert any(set(cl[folds == f]) & set(cl[folds != f]) for f in range(5))


def test_every_row_assigned_and_balanced():
    seqs, _ = _family()
    cl = cluster_by_similarity(seqs, 0.5)
    folds = group_folds(cl, 5, 0)
    assert len(folds) == len(seqs) and set(folds) == set(range(5))
    assert np.bincount(folds).max() - np.bincount(folds).min() <= 16


def test_pick_threshold_caps_cluster_size():
    seqs, _ = _family()
    th, cl = pick_threshold(jaccard_matrix(seqs), 0.2)
    assert np.bincount(cl).max() <= 0.2 * len(seqs)
