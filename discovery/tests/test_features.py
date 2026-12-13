import numpy as np

from brc_discovery.features import AA, descriptor_matrix, descriptors, kmer_counts

H = "EVQLVESGGGLVQPGGSLRLSCAASGFTFSSYAMSWVRQAPGKGLEWVSAISGSGGSTYYADSVKGRFTISRDNSKNTLYLQMNSLRAEDTAVYYCAK"


def test_descriptor_shapes_and_values():
    m = descriptor_matrix([H, H[:50]])
    assert m.shape == (2, 4)
    assert m[0, 0] == len(H)
    assert descriptors("KKDE")[1] == 0.0 and descriptors("KKK")[1] == 3.0


def test_kmer_shape_and_normalised():
    x = kmer_counts([H, H[:40]], 2)
    assert x.shape == (2, len(AA) ** 2)
    assert np.allclose(x.sum(1), 1.0)


def test_esm_embedding_shape_and_padding_invariance():
    import pytest
    pytest.importorskip("torch")          # only in requirements/discovery.lock.txt, not in the CI environment
    pytest.importorskip("transformers")

    from brc_discovery.features import esm_embed
    try:
        a = esm_embed([H, H[:40]], batch_size=2)
        b = esm_embed([H], batch_size=1)
    except OSError:
        pytest.skip("ESM-2 35M weights not available offline")
    assert a.shape == (2, 480)
    assert np.allclose(a[0], b[0], atol=1e-4)  # batching/padding must not change the embedding
