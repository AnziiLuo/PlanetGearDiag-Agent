from __future__ import annotations

from typing import Any, Iterable

from core.ids import new_embedding_id
from db.repositories.chunk_repository import ChunkRepository
from db.repositories.embedding_repository import EmbeddingRepository
from rag.embedding.embedding_cache import EmbeddingCache
from rag.embedding.embedding_provider import BaseEmbeddingProvider
from schemas.chunk_schema import DocumentChunk


class EmbeddingPipeline:
    """阶段六:统一的嵌入入口,处理 chunk 与 knowledge card。

    立场(规划 12 节):
    - 对 ``DocumentChunk``:直接嵌入 ``chunk.text``,并把 ``embedding_id`` 写回 chunks 表;
    - 对 ``KnowledgeCard``:把 title + 关键字段拼成一个 *textual projection*,
      然后嵌入(因为卡片没有单一 ``text`` 字段);
    - 失败的 embedding 不会阻塞 ingestion,只在 ``warnings`` 中累积;
    - 默认 ``MockEmbeddingProvider``,真实部署可换 OpenAI / 本地模型。
    """

    def __init__(
        self,
        provider: BaseEmbeddingProvider,
        embedding_repo: EmbeddingRepository,
        chunk_repo: ChunkRepository | None = None,
        cache: EmbeddingCache | None = None,
    ) -> None:
        self.provider = provider
        self.embedding_repo = embedding_repo
        self.chunk_repo = chunk_repo
        self.cache = cache or EmbeddingCache()

    def embed_chunks(self, chunks: Iterable[DocumentChunk]) -> list[dict]:
        records: list[dict] = []
        for chunk in chunks:
            existing = self.embedding_repo.get_by_item("chunk", chunk.chunk_id)
            if existing is not None:
                records.append(existing)
                continue
            vector = self._embed_with_cache(chunk.text)
            record = self.embedding_repo.create(
                embedding_id=new_embedding_id(),
                item_type="chunk",
                item_id=chunk.chunk_id,
                provider=self.provider.name,
                model=self.provider.model,
                embedding=vector,
                metadata={
                    "document_id": chunk.document_id,
                    "chunk_type": chunk.chunk_type,
                    "section_title": chunk.section_title,
                },
            )
            if self.chunk_repo is not None:
                self.chunk_repo.attach_embedding(chunk.chunk_id, record["embedding_id"])
            records.append(record)
        return records

    def embed_cards(self, cards: Iterable[Any]) -> list[dict]:
        records: list[dict] = []
        for card in cards:
            card_id = card.card_id
            existing = self.embedding_repo.get_by_item("knowledge_card", card_id)
            if existing is not None:
                records.append(existing)
                continue
            text = self._project_card_to_text(card)
            vector = self._embed_with_cache(text)
            record = self.embedding_repo.create(
                embedding_id=new_embedding_id(),
                item_type="knowledge_card",
                item_id=card_id,
                provider=self.provider.name,
                model=self.provider.model,
                embedding=vector,
                metadata={"card_type": card.card_type},
            )
            records.append(record)
        return records

    def embed_query(self, query_text: str) -> list[float]:
        return self._embed_with_cache(query_text)

    def _embed_with_cache(self, text: str) -> list[float]:
        cached = self.cache.get(self.provider.name, self.provider.model, text)
        if cached is not None:
            return cached
        vector = self.provider.embed_text(text)
        self.cache.set(self.provider.name, self.provider.model, text, vector)
        return vector

    @staticmethod
    def _project_card_to_text(card: Any) -> str:
        parts: list[str] = [card.card_type]
        for attr in (
            "title",
            "method_name",
            "fault_type",
            "formula_name",
            "case_id",
            "limitation_text",
        ):
            value = getattr(card, attr, None)
            if value:
                parts.append(str(value))
        for attr in (
            "main_findings",
            "applicable_conditions",
            "limitations",
            "expected_signal_features",
            "useful_methods",
            "observed_features",
            "effective_methods",
            "misleading_methods",
            "expert_notes",
        ):
            value = getattr(card, attr, None) or []
            if value:
                parts.append(" ".join(str(v) for v in value))
        return "\n".join(parts)
