"""Sequence-similarity-aware splits.

Sequences are clustered by k-mer Jaccard similarity (single linkage over a
threshold graph) and whole clusters are assigned to folds. Pure numpy, no
external aligner needed; mmseqs would be the production choice (ADR 0008).
"""
from __future__ import annotations

import numpy as np


def kmer_set(seq: str, k: int = 3) -> frozenset[str]:
    return frozenset(seq[i : i + k] for i in range(len(seq) - k + 1))


def jaccard_matrix(seqs: list[str], k: int = 3) -> np.ndarray:
    sets = [kmer_set(s, k) for s in seqs]
    n = len(sets)
    m = np.eye(n)
    for i in range(n):
        for j in range(i + 1, n):
            u = len(sets[i] | sets[j])
            m[i, j] = m[j, i] = len(sets[i] & sets[j]) / u if u else 0.0
    return m


def cluster_from_sim(sim: np.ndarray, threshold: float) -> np.ndarray:
    """Single-linkage connected components of the graph sim >= threshold."""
    n = len(sim)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    ii, jj = np.where(np.triu(sim >= threshold, 1))
    for i, j in zip(ii, jj, strict=True):
        parent[find(i)] = find(j)
    _, labels = np.unique([find(i) for i in range(n)], return_inverse=True)
    return labels


def cluster_by_similarity(seqs: list[str], threshold: float = 0.5, k: int = 3) -> np.ndarray:
    return cluster_from_sim(jaccard_matrix(seqs, k), threshold)


def pick_threshold(sim: np.ndarray, max_frac: float = 0.2):
    """Lowest threshold (= strictest split) whose largest cluster is <= max_frac of the data,
    so that 5 folds stay balanceable. Returns (threshold, labels)."""
    for th in np.arange(0.40, 0.96, 0.05):
        cl = cluster_from_sim(sim, float(th))
        if np.bincount(cl).max() <= max_frac * len(sim):
            return float(round(th, 2)), cl
    raise ValueError("no threshold yields balanced clusters")


def group_folds(groups: np.ndarray, n_folds: int = 5, seed: int = 0) -> np.ndarray:
    """Assign whole groups to folds (greedy balance, largest first). Returns fold id per row."""
    rng = np.random.default_rng(seed)
    ids, counts = np.unique(groups, return_counts=True)
    order = np.argsort(-counts + rng.random(len(counts)) * 0.5)
    load = np.zeros(n_folds)
    fold_of = {}
    for o in order:
        f = int(np.argmin(load))
        fold_of[ids[o]] = f
        load[f] += counts[o]
    return np.array([fold_of[g] for g in groups])


def random_folds(n: int, n_folds: int = 5, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.permutation(np.arange(n) % n_folds)
