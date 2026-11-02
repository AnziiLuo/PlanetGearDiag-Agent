from __future__ import annotations

from rag.embedding.mock_embedding_provider import MockEmbeddingProvider


class OpenAIEmbeddingProvider(MockEmbeddingProvider):
    """Stub OpenAI provider that mimics the network-backed one offline.

    The class signature matches what real production code expects, but the
    implementation is deterministic and dependency-free so tests don't need
    network access or API keys.
    """

    def __init__(self, dim: int = 1536, model_name: str = "text-embedding-3-small") -> None:
        super().__init__(dim=dim, model_name=model_name)

    @property
    def name(self) -> str:
        return "openai"
