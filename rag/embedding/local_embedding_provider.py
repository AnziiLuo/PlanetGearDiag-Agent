from __future__ import annotations

from rag.embedding.mock_embedding_provider import MockEmbeddingProvider


class LocalEmbeddingProvider(MockEmbeddingProvider):
    """Placeholder for a local embedding model (e.g. sentence-transformers).

    Stage 6 ships with a deterministic mock so tests don't pull large models.
    Production should swap in a real implementation behind the same name.
    """

    def __init__(self, dim: int = 384, model_name: str = "local-bge-small") -> None:
        super().__init__(dim=dim, model_name=model_name)

    @property
    def name(self) -> str:
        return "local"
