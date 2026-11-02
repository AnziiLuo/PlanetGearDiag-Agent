from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from db.repositories.chunk_repository import ChunkRepository
from db.repositories.document_repository import DocumentRepository
from db.repositories.knowledge_card_repository import KnowledgeCardRepository
from db.repositories.embedding_repository import EmbeddingRepository
from rag.chunking.case_chunker import CaseChunker
from rag.chunking.chunk_quality_filter import ChunkQualityFilter
from rag.chunking.formula_chunker import FormulaChunker
from rag.chunking.method_chunker import MethodChunker
from rag.chunking.section_chunker import SectionChunker
from rag.document_ingestion.ingest_documents import DocumentIngestService
from rag.embedding.embedding_pipeline import EmbeddingPipeline
from rag.knowledge_cards.card_builder import KnowledgeCardBuilder
from schemas.chunk_schema import DocumentChunk
from schemas.document_schema import DocumentRecord


@dataclass
class IngestResult:
    """文档接入流水线的统一返回结构。

    阶段六 a 仅由 ``IngestPipeline`` 填充;阶段六 b 引入双 backend 后,
    ``LocalRAGBackend`` 与 ``NotebookLMRAGBackend`` 的 ingest 入口都返回本结构,
    新增 ``backend_name`` / ``extra`` 字段允许 backend 透传自定义负载
    (如 NotebookLM 的 notebook_id / source_id),阶段六 a 旧调用方不受影响。
    """

    document: DocumentRecord
    chunks: list[DocumentChunk]
    cards: list
    embeddings: list[dict]
    warnings: list[str]
    backend_name: str = "local"
    extra: dict = field(default_factory=dict)


class IngestPipeline:
    """阶段六:文档接入端到端流水线 (load → parse → chunk → cards → embed)。

    设计目标(规划 5 / 9 / 21 节):
    - 一次调用完成 ingest, 把 IngestResult 整体返还,UI/CI 都直接消费;
    - 每个 repo 都可选,便于单元测试: 传 ``None`` 即跳过该副作用;
    - chunker / card_builder / embedding 各阶段失败都会落到 ``warnings`` 字段,
      不抛异常,以保证 batch ingest 不会因为单文件中断;
    - run_text 与 run 共享同一处理路径,避免分支偏移。
    """

    def __init__(
        self,
        *,
        ingest_service: DocumentIngestService | None = None,
        document_repo: DocumentRepository | None = None,
        chunk_repo: ChunkRepository | None = None,
        card_repo: KnowledgeCardRepository | None = None,
        embedding_repo: EmbeddingRepository | None = None,
        embedding_pipeline: EmbeddingPipeline | None = None,
        card_builder: KnowledgeCardBuilder | None = None,
    ) -> None:
        self.ingest_service = ingest_service or DocumentIngestService()
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.card_repo = card_repo
        self.embedding_repo = embedding_repo
        self.embedding_pipeline = embedding_pipeline
        self.card_builder = card_builder or KnowledgeCardBuilder()
        self.section_chunker = SectionChunker()
        self.method_chunker = MethodChunker()
        self.formula_chunker = FormulaChunker()
        self.case_chunker = CaseChunker()
        self.quality_filter = ChunkQualityFilter()

    def run(self, path: Path, raw_metadata: dict | None = None) -> IngestResult:
        record, loaded = self.ingest_service.ingest_path(path, raw_metadata)
        return self._run_with_loaded(record, loaded)

    def run_text(
        self,
        *,
        filename: str,
        text: str,
        raw_metadata: dict | None = None,
        document_type: str = "unknown",
    ) -> IngestResult:
        record, loaded = self.ingest_service.ingest_text(
            filename=filename,
            text=text,
            raw_metadata=raw_metadata,
            document_type=document_type,
        )
        return self._run_with_loaded(record, loaded)

    def _run_with_loaded(self, record: DocumentRecord, loaded) -> IngestResult:
        warnings: list[str] = []

        if self.document_repo is not None:
            existing = self.document_repo.get_by_hash(record.file_hash)
            if existing is not None:
                record = existing
            else:
                record = self.document_repo.create(record)

        chunks: list[DocumentChunk] = []
        text = loaded.text or ""
        case_metadata = {"case_record": loaded.metadata.get("case_record")} if loaded.metadata.get("case_record") else {}
        if record.document_type == "case_record":
            case_chunks = self.case_chunker.chunk(record.document_id, text, case_metadata)
            chunks.extend(case_chunks)
        else:
            chunks.extend(self.section_chunker.chunk(record.document_id, text))
            chunks.extend(self.method_chunker.chunk(record.document_id, text))
            chunks.extend(self.formula_chunker.chunk(record.document_id, text))

        chunks = self.quality_filter.filter(chunks)
        if not chunks:
            warnings.append("no_chunks_extracted")

        if self.chunk_repo is not None and chunks:
            chunks = self.chunk_repo.create_many(chunks)
            if self.document_repo is not None:
                self.document_repo.update_status(record.document_id, chunk_status="chunked")
                record = record.model_copy(update={"chunk_status": "chunked"})

        cards, card_warnings = self.card_builder.build_cards_for_document(record, chunks)
        warnings.extend(card_warnings)
        if self.card_repo is not None and cards:
            self.card_repo.create_many(cards)

        embeddings: list[dict] = []
        if self.embedding_pipeline is not None and chunks:
            embeddings.extend(self.embedding_pipeline.embed_chunks(chunks))
            if cards:
                embeddings.extend(self.embedding_pipeline.embed_cards(cards))
            if self.document_repo is not None:
                self.document_repo.update_status(record.document_id, embedding_status="embedded")
                record = record.model_copy(update={"embedding_status": "embedded"})

        return IngestResult(
            document=record,
            chunks=chunks,
            cards=cards,
            embeddings=embeddings,
            warnings=warnings,
        )
