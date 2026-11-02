from __future__ import annotations

from typing import Any

from db.repositories.chunk_repository import ChunkRepository
from db.repositories.embedding_repository import EmbeddingRepository
from db.repositories.knowledge_card_repository import KnowledgeCardRepository
from rag.embedding.embedding_pipeline import EmbeddingPipeline
from schemas.retrieval_schema import RetrievedItem


class VectorRetriever:
    """阶段六:基于余弦相似度的向量检索器。

    检索范围:
    - chunk(``DocumentChunk``)
    - knowledge_card(各类卡片)

    立场:
    - 默认走 ``MockEmbeddingProvider``,所以即使没装 OpenAI / 本地模型也能跑通;
    - ``embedding_repo.search_similar`` 返回 ``(item_type, item_id, score)``,
      然后通过 ``_load_item`` 把对应文本/元数据补回来,组装成 ``RetrievedItem``;
    - top_k 在外层 HybridRetriever 已乘以 3,本类直接按需返回。
    """

    def __init__(
        self,
        embedding_pipeline: EmbeddingPipeline,
        embedding_repo: EmbeddingRepository,
        chunk_repo: ChunkRepository,
        card_repo: KnowledgeCardRepository,
    ) -> None:
        self.embedding_pipeline = embedding_pipeline
        self.embedding_repo = embedding_repo
        self.chunk_repo = chunk_repo
        self.card_repo = card_repo

    def retrieve(
        self,
        query_text: str,
        top_k: int = 8,
        item_types: tuple[str, ...] = ("chunk", "knowledge_card"),
    ) -> list[RetrievedItem]:
        query_vector = self.embedding_pipeline.embed_query(query_text)
        items: list[RetrievedItem] = []
        for item_type in item_types:
            hits = self.embedding_repo.search_similar(
                query_vector,
                top_k=top_k * 2,
                item_type=item_type,
            )
            for hit in hits:
                resolved = self._resolve(hit.item_type, hit.item_id)
                if resolved is None:
                    continue
                text, metadata, document_id, card_id, chunk_id = resolved
                items.append(
                    RetrievedItem(
                        item_id=hit.item_id,
                        item_type=hit.item_type,  # type: ignore[arg-type]
                        document_id=document_id,
                        chunk_id=chunk_id,
                        card_id=card_id,
                        text=text,
                        metadata=metadata,
                        vector_score=hit.score,
                        final_score=hit.score,
                    )
                )
        items.sort(key=lambda it: it.final_score, reverse=True)
        return items[:top_k]

    def _resolve(self, item_type: str, item_id: str):
        if item_type == "chunk":
            chunk = self.chunk_repo.get(item_id)
            if chunk is None:
                return None
            return (
                chunk.text,
                {
                    "chunk_type": chunk.chunk_type,
                    "section_title": chunk.section_title,
                    **(chunk.metadata or {}),
                },
                chunk.document_id,
                None,
                chunk.chunk_id,
            )
        if item_type == "knowledge_card":
            card = self.card_repo.get(item_id)
            if card is None:
                return None
            card_json = card.get("card_json") or {}
            text = self._project_card(card_json)
            return (
                text,
                {"card_type": card.get("card_type"), **(card_json or {})},
                card_json.get("document_id"),
                card.get("card_id"),
                None,
            )
        return None

    @staticmethod
    def _project_card(card_json: dict[str, Any]) -> str:
        parts = [str(card_json.get("card_type", ""))]
        for key in (
            "title",
            "method_name",
            "fault_type",
            "formula_name",
            "limitation_text",
            "case_id",
        ):
            value = card_json.get(key)
            if value:
                parts.append(str(value))
        for key in (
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
            value = card_json.get(key) or []
            if value:
                parts.append(" ".join(str(v) for v in value))
        return "\n".join(parts)
