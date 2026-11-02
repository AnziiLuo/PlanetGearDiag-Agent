from __future__ import annotations

import math

from rag.embedding.embedding_cache import EmbeddingCache
from rag.embedding.mock_embedding_provider import MockEmbeddingProvider


def test_mock_provider_dimension_consistent():
    p = MockEmbeddingProvider(dim=64)
    vecs = p.embed_texts(["hello world", "another text"])
    assert len(vecs) == 2
    for v in vecs:
        assert len(v) == 64
        norm = math.sqrt(sum(x * x for x in v))
        assert 0.95 <= norm <= 1.05


def test_mock_provider_deterministic():
    p = MockEmbeddingProvider(dim=32)
    a = p.embed_text("planetary gearbox envelope spectrum")
    b = p.embed_text("planetary gearbox envelope spectrum")
    assert a == b


def test_similar_texts_have_higher_similarity_than_unrelated():
    p = MockEmbeddingProvider(dim=64)
    a = p.embed_text("planetary gearbox envelope spectrum diagnosis")
    b = p.embed_text("planetary gearbox fault diagnosis using envelope")
    c = p.embed_text("totally unrelated cooking recipe")

    def cos(x, y):
        return sum(i * j for i, j in zip(x, y))

    assert cos(a, b) > cos(a, c)


def test_embedding_cache_lru():
    cache = EmbeddingCache(max_entries=2)
    cache.set("mock", "m1", "a", [0.1])
    cache.set("mock", "m1", "b", [0.2])
    cache.set("mock", "m1", "c", [0.3])
    assert cache.get("mock", "m1", "a") is None  # evicted
    assert cache.get("mock", "m1", "c") == [0.3]
