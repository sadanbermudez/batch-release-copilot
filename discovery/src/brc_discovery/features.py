"""Sequence features: descriptors, k-mer counts, ESM-2 mean-pooled embeddings."""
from __future__ import annotations

import itertools

import numpy as np

AA = "ACDEFGHIKLMNPQRSTVWY"
KD = dict(zip(AA, [1.8, 2.5, -3.5, -3.5, 2.8, -0.4, -3.2, 4.5, -3.9, 3.8, 1.9, -3.5,
                   -1.6, -3.5, -4.5, -0.8, -0.7, 4.2, -0.9, -1.3], strict=True))  # Kyte-Doolittle


def descriptors(seq: str) -> list[float]:
    """length, net charge at pH~7.4 (K,R +1; D,E -1; H +0.1), mean KD hydropathy, aromatic fraction."""
    n = len(seq)
    charge = sum(seq.count(a) for a in "KR") - sum(seq.count(a) for a in "DE") + 0.1 * seq.count("H")
    hyd = sum(KD.get(a, 0.0) for a in seq) / n
    aro = sum(seq.count(a) for a in "FWY") / n
    return [float(n), float(charge), hyd, aro]


def descriptor_matrix(seqs: list[str]) -> np.ndarray:
    return np.array([descriptors(s) for s in seqs])


def kmer_counts(seqs: list[str], k: int = 2) -> np.ndarray:
    idx = {"".join(p): i for i, p in enumerate(itertools.product(AA, repeat=k))}
    x = np.zeros((len(seqs), len(idx)))
    for r, s in enumerate(seqs):
        for i in range(len(s) - k + 1):
            j = idx.get(s[i : i + k])
            if j is not None:
                x[r, j] += 1
        x[r] /= max(len(s) - k + 1, 1)
    return x


# Hub revisions the reported numbers were produced with (supply-chain pin; bump deliberately).
ESM_REVISIONS = {
    "facebook/esm2_t12_35M_UR50D": "6fbf070e65b0b7291e7bbcd451118c216cff79d8",
    "facebook/esm2_t30_150M_UR50D": "a695f6045e2e32885fa60af20c13cb35398ce30c",
}


def esm_embed(seqs: list[str], model_name: str = "facebook/esm2_t12_35M_UR50D",
              batch_size: int = 8, max_len: int = 512) -> np.ndarray:
    """Mean-pooled last-layer embeddings (special tokens and padding excluded)."""
    import torch
    from transformers import AutoModel, AutoTokenizer

    if model_name not in ESM_REVISIONS:
        raise ValueError(f"no pinned revision for {model_name}; add it to ESM_REVISIONS")
    rev = ESM_REVISIONS[model_name]
    tok = AutoTokenizer.from_pretrained(model_name, revision=rev)
    model = AutoModel.from_pretrained(model_name, revision=rev).eval()
    out = []
    order = np.argsort([len(s) for s in seqs])
    with torch.no_grad():
        for b in range(0, len(seqs), batch_size):
            batch = [seqs[i] for i in order[b : b + batch_size]]
            enc = tok(batch, return_tensors="pt", padding=True, truncation=True, max_length=max_len)
            h = model(**enc).last_hidden_state
            mask = enc["attention_mask"].clone()
            mask[:, 0] = 0
            lens = enc["attention_mask"].sum(1) - 1
            mask[torch.arange(len(batch)), lens] = 0  # EOS
            m = mask.unsqueeze(-1).float()
            out.append(((h * m).sum(1) / m.sum(1)).numpy())
    emb = np.concatenate(out)
    res = np.empty_like(emb)
    res[order] = emb
    return res
