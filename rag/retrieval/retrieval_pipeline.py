from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_retrieval_query_id
from db.repositories.retrieval_query_repository import RetrievalQueryRepository
from db.repositories.retrieval_result_repository import RetrievalResultRepository
from rag.retrieval.bm25_retriever import BM25Retriever
from rag.retrieval.hybrid_retriever import HybridRetriever
from rag.retrieval.metadata_filter_builder import MetadataFilterBuilder
from rag.retrieval.query_builder import RAGQueryBuilder
from rag.retrieval.query_expander import QueryExpander
from rag.retrieval.reranker import RuleBasedReranker
from rag.retrieval.vector_retriever import VectorRetriever
from schemas.retrieval_schema import RetrievalQuery, RetrievalResult


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class RetrievalPipeline:
    """End-to-end retrieval orchestrator.

    Steps:
        1. Build a RetrievalQuery (with metadata filters and expansions).
        2. Run hybrid retrieval.
        3. Rule-rerank.
        4. Persist query + result for tracing.
    """

    def __init__(
        self,
        *,
        vector_retriever: VectorRetriever,
        bm25_retriever: BM25Retriever,
        reranker: RuleBasedReranker | None = None,
        filter_builder: MetadataFilterBuilder | None = None,
        query_builder: RAGQueryBuilder | None = None,
        query_expander: QueryExpander | None = None,
        query_repo: RetrievalQueryRepository | None = None,
        result_repo: RetrievalResultRepository | None = None,
        vector_weight: float = 0.65,
        bm25_weight: float = 0.35,
    ) -> None:
        self.vector_retriever = vector_retriever
        self.bm25_retriever = bm25_retriever
        self.hybrid = HybridRetriever(
            vector_retriever=vector_retriever,
            bm25_retriever=bm25_retriever,
            vector_weight=vector_weight,
            bm25_weight=bm25_weight,
        )
        self.reranker = reranker or RuleBasedReranker()
        self.filter_builder = filter_builder or MetadataFilterBuilder()
        self.query_builder = query_builder or RAGQueryBuilder()
        self.query_expander = query_expander or QueryExpander()
        self.query_repo = query_repo
        self.result_repo = result_repo

    def run(
        self,
        *,
        purpose: str,
        query_text: str,
        session_context: dict | None = None,
        top_k: int = 8,
        session_id: str | None = None,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
    ) -> RetrievalResult:
        filters = self.filter_builder.build(session_context, purpose)
        expansions = self.query_expander.expand(query_text)
        query = RetrievalQuery(
            query_id=new_retrieval_query_id(),
            session_id=session_id,
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
            purpose=purpose,  # type: ignore[arg-type]
            query_text=query_text,
            expanded_queries=expansions,
            metadata_filters=filters,
            top_k=top_k,
            created_at=utcnow_naive(),
        )
        if self.query_repo is not None:
            self.query_repo.create(query)
        result = self.hybrid.retrieve(query)
        result.items = self.reranker.rerank(result.items, session_context, purpose)
        if self.result_repo is not None:
            self.result_repo.create(result)
        return result
