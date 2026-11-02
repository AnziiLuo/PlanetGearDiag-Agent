from __future__ import annotations

from datetime import datetime, timezone

from rag.retrieval.bm25_retriever import BM25Retriever
from rag.retrieval.vector_retriever import VectorRetriever
from schemas.retrieval_schema import RetrievalQuery, RetrievalResult, RetrievedItem


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class HybridRetriever:
    """阶段六:向量检索 + BM25 检索的 *后融合* (late-fusion) 实现。

    立场(对应阶段六规划 13.5 节):
    - 向量 / BM25 两路并行,各取 ``top_k * 1+`` 份候选;
    - 同一 item_id 的 vector_score 与 bm25_score 加权累加,避免单路漏检;
    - 默认权重 ``vector_weight=0.65, bm25_weight=0.35``,可通过
      ``configs/retrieval.yaml`` 调整(注:本类不读 yaml,装配在 ``rag.factory``)。

    注意事项:
    - 向量索引或 BM25 索引为空都不抛异常,只在 warnings 中记录;
    - 真正的 metadata 过滤放在外层 RetrievalPipeline,本类只关心相关性融合。
    """

    def __init__(
        self,
        vector_retriever: VectorRetriever,
        bm25_retriever: BM25Retriever,
        vector_weight: float = 0.65,
        bm25_weight: float = 0.35,
    ) -> None:
        self.vector_retriever = vector_retriever
        self.bm25_retriever = bm25_retriever
        self.vector_weight = vector_weight
        self.bm25_weight = bm25_weight

    def retrieve(self, query: RetrievalQuery) -> RetrievalResult:
        warnings: list[str] = []
        chunk_types = self._extract_chunk_types(query.metadata_filters)
        item_types = self._extract_item_types(query.metadata_filters)
        vector_items = self.vector_retriever.retrieve(
            query.query_text,
            top_k=max(query.top_k, 4),
            item_types=item_types,
        )
        bm25_items = self.bm25_retriever.retrieve(
            query.query_text,
            top_k=max(query.top_k, 4),
            chunk_types=chunk_types,
        )
        merged = self._merge(vector_items, bm25_items)
        if not merged:
            warnings.append("no_retrieval_hits")
        merged.sort(key=lambda it: it.final_score, reverse=True)
        return RetrievalResult(
            query_id=query.query_id,
            purpose=query.purpose,
            items=merged[: query.top_k],
            retrieval_mode="hybrid",
            warnings=warnings,
            created_at=utcnow_naive(),
        )

    def _merge(self, vector_items: list[RetrievedItem], bm25_items: list[RetrievedItem]) -> list[RetrievedItem]:
        by_id: dict[str, RetrievedItem] = {}
        for item in vector_items:
            v_score = item.vector_score or 0.0
            item.hybrid_score = self.vector_weight * v_score
            item.final_score = item.hybrid_score
            by_id[item.item_id] = item
        for item in bm25_items:
            existing = by_id.get(item.item_id)
            if existing is None:
                item.hybrid_score = self.bm25_weight * (item.bm25_score or 0.0)
                item.final_score = item.hybrid_score
                by_id[item.item_id] = item
            else:
                existing.bm25_score = item.bm25_score
                existing.hybrid_score = (existing.hybrid_score or 0.0) + self.bm25_weight * (item.bm25_score or 0.0)
                existing.final_score = existing.hybrid_score
        return list(by_id.values())

    @staticmethod
    def _extract_chunk_types(filters: dict | None) -> list[str] | None:
        if not filters:
            return None
        chunk_types = filters.get("chunk_types")
        if isinstance(chunk_types, list):
            return [str(c) for c in chunk_types]
        return None

    @staticmethod
    def _extract_item_types(filters: dict | None) -> tuple[str, ...]:
        if not filters:
            return ("chunk", "knowledge_card")
        item_types = filters.get("item_types")
        if isinstance(item_types, list) and item_types:
            return tuple(str(it) for it in item_types)
        return ("chunk", "knowledge_card")
