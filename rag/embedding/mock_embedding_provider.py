from __future__ import annotations

import hashlib
import math

from rag.embedding.embedding_provider import BaseEmbeddingProvider


class MockEmbeddingProvider(BaseEmbeddingProvider):
    """Deterministic, hash-based embedding for tests and offline runs.

    Produces a unit vector seeded by sha256 of the input text. Two texts with
    the same content yield the same embedding, so cosine similarity behaves
    sensibly for repeated chunks. The hash is mixed with token unigrams so
    related texts produce vectors with non-trivial cosine similarity.
    """

    def __init__(self, dim: int = 64, model_name: str = "mock-stage6") -> None:
        self.dim = max(8, int(dim))
        self._model_name = model_name

    @property
    def name(self) -> str:
        return "mock"

    @property
    def model(self) -> str:
        return self._model_name

    def embedding_dimension(self) -> int:
        return self.dim

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def _embed_one(self, text: str) -> list[float]:
        normalized = (text or "").strip().lower()
        vec = [0.0] * self.dim
        if not normalized:
            vec[0] = 1.0
            return vec
        for token in normalized.split():
            digest = hashlib.sha1(token.encode("utf-8", errors="ignore")).digest()
            for i in range(self.dim):
                byte = digest[i % len(digest)]
                vec[i] += ((byte / 255.0) * 2.0) - 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        if norm < 1e-12:
            vec[0] = 1.0
            return vec
        return [v / norm for v in vec]
