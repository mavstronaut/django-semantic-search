import numpy as np

from search.embeddings import EMBEDDING_DIMENSIONS, HashingEmbedder


def test_hashing_embedder_is_normalized_and_deterministic():
    embedder = HashingEmbedder()
    first = embedder.embed_passages(["laser cutter safety"])
    second = embedder.embed_passages(["laser cutter safety"])
    assert first.shape == (1, EMBEDDING_DIMENSIONS)
    assert np.allclose(first, second)
    assert np.isclose(np.linalg.norm(first[0]), 1.0)


def test_hashing_embedder_scores_shared_words_higher():
    embedder = HashingEmbedder()
    query = embedder.embed_queries(["rent a locker"])[0]
    related, unrelated = embedder.embed_passages(["locker rent prices", "laser cutter fumes"])
    assert query @ related > query @ unrelated
