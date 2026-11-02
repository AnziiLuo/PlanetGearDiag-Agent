from __future__ import annotations

from datetime import datetime, timezone

from db.repositories.chunk_repository import ChunkRepository
from db.repositories.document_repository import DocumentRepository
from db.repositories.embedding_repository import EmbeddingRepository
from db.repositories.knowledge_card_repository import KnowledgeCardRepository
from db.repositories.retrieval_query_repository import RetrievalQueryRepository
from db.repositories.retrieval_result_repository import RetrievalResultRepository
from rag.embedding.embedding_pipeline import EmbeddingPipeline
from rag.embedding.mock_embedding_provider import MockEmbeddingProvider
from rag.retrieval.bm25_retriever import BM25Retriever
from rag.retrieval.hybrid_retriever import HybridRetriever
from rag.retrieval.metadata_filter_builder import MetadataFilterBuilder
from rag.retrieval.retrieval_pipeline import RetrievalPipeline
from rag.retrieval.reranker import RuleBasedReranker
from rag.retrieval.vector_retriever import VectorRetriever
from schemas.chunk_schema import DocumentChunk
from schemas.document_schema import DocumentMetadata, DocumentRecord


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _seed(db_session, *, doc_id: str, asset_types: list[str], operating_conditions: list[str], chunk_text: str, chunk_id: str):
    document = DocumentRecord(
        document_id=doc_id,
        filename=f"{doc_id}.md",
        file_uri=f"memory://{doc_id}",
        file_hash=doc_id,
        document_type="paper",
        metadata=DocumentMetadata(
            title=doc_id,
            document_type="paper",
            asset_types=asset_types,
            operating_conditions=operating_conditions,
            evidence_level="lab_seeded_fault",
        ),
        parse_status="parsed",
        chunk_status="chunked",
        embedding_status="embedded",
        created_at=_now(),
    )
    DocumentRepository(db_session).create(document)
    chunk = DocumentChunk(
        chunk_id=chunk_id,
        document_id=doc_id,
        chunk_type="section",
        text=chunk_text,
        token_count=len(chunk_text.split()),
        metadata={
            "asset_types": asset_types,
            "operating_conditions": operating_conditions,
            "evidence_level": "lab_seeded_fault",
        },
        created_at=_now(),
    )
    ChunkRepository(db_session).create_many([chunk])
    return document, chunk


def test_hybrid_retrieval_prefers_relevant_chunk(db_session):
    _seed(
        db_session,
        doc_id="DOC_a",
        asset_types=["planetary_gearbox"],
        operating_conditions=["constant_speed"],
        chunk_text="planetary gearbox envelope spectrum variable speed limitation analysis",
        chunk_id="CHUNK_a",
    )
    _seed(
        db_session,
        doc_id="DOC_b",
        asset_types=["other"],
        operating_conditions=["unknown"],
        chunk_text="unrelated cnn image classification deep learning topic",
        chunk_id="CHUNK_b",
    )

    embedding_repo = EmbeddingRepository(db_session)
    chunk_repo = ChunkRepository(db_session)
    card_repo = KnowledgeCardRepository(db_session)
    provider = MockEmbeddingProvider(dim=64)
    pipeline = EmbeddingPipeline(provider=provider, embedding_repo=embedding_repo, chunk_repo=chunk_repo)
    pipeline.embed_chunks(chunk_repo.list_all())

    vector = VectorRetriever(pipeline, embedding_repo, chunk_repo, card_repo)
    bm25 = BM25Retriever(chunk_repo)
    retrieval_pipeline = RetrievalPipeline(
        vector_retriever=vector,
        bm25_retriever=bm25,
        reranker=RuleBasedReranker(),
        filter_builder=MetadataFilterBuilder(),
        query_repo=RetrievalQueryRepository(db_session),
        result_repo=RetrievalResultRepository(db_session),
    )

    result = retrieval_pipeline.run(
        purpose="failure_feature",
        query_text="envelope spectrum planetary gearbox limitation",
        session_context={"asset_type": "planetary_gearbox", "quality_state": {"speed_condition": "constant_speed"}},
        top_k=2,
    )
    assert result.items, "expected at least one item"
    top_ids = [item.chunk_id for item in result.items[:1]]
    assert "CHUNK_a" in top_ids
