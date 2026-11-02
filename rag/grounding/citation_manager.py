from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_citation_id
from db.repositories.chunk_repository import ChunkRepository
from db.repositories.document_repository import DocumentRepository
from schemas.citation_schema import CitationRecord
from schemas.rag_claim_schema import RAGClaim


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CitationManager:
    """阶段六:根据 RAGClaim 的 source_chunk_ids 物化为 CitationRecord。

    立场(规划 14 节):
    - 每条 RAGClaim 必须能定位到 chunk 级别(而不是只引整篇文章);
    - 本类把 document 元信息 + chunk 文本预览拼成 CitationRecord;
    - ``preview_length=280`` 默认截断,UI 中再渲染时可二次截断。
    """

    def __init__(
        self,
        document_repo: DocumentRepository,
        chunk_repo: ChunkRepository | None = None,
        preview_length: int = 280,
    ) -> None:
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.preview_length = preview_length

    def build_for_claim(
        self,
        claim: RAGClaim,
        citation_context: str | None = None,
    ) -> list[CitationRecord]:
        records: list[CitationRecord] = []
        chunk_ids = list(claim.source_chunk_ids or [])
        document_ids = list(claim.source_document_ids or [])
        # Build one citation per chunk if available, otherwise per document.
        if chunk_ids and self.chunk_repo is not None:
            for chunk_id in chunk_ids:
                chunk = self.chunk_repo.get(chunk_id)
                if chunk is None:
                    continue
                doc = self.document_repo.get(chunk.document_id)
                records.append(self._make_record(claim, doc, chunk_id, chunk.text, citation_context))
        else:
            for doc_id in document_ids:
                doc = self.document_repo.get(doc_id)
                if doc is None:
                    continue
                records.append(self._make_record(claim, doc, None, None, citation_context))
        return records

    def _make_record(
        self,
        claim: RAGClaim,
        document,
        chunk_id: str | None,
        chunk_text: str | None,
        citation_context: str | None,
    ) -> CitationRecord:
        meta = document.metadata if document is not None else None
        preview = (chunk_text or "")[: self.preview_length] if chunk_text else None
        return CitationRecord(
            citation_id=new_citation_id(),
            source_document_id=document.document_id if document is not None else "",
            source_chunk_id=chunk_id,
            source_card_id=(claim.source_card_ids[0] if claim.source_card_ids else None),
            title=getattr(meta, "title", None) if meta is not None else None,
            authors=list(getattr(meta, "authors", [])) if meta is not None else [],
            year=getattr(meta, "year", None) if meta is not None else None,
            venue=getattr(meta, "venue", None) if meta is not None else None,
            url=getattr(meta, "url", None) if meta is not None else None,
            doi=getattr(meta, "doi", None) if meta is not None else None,
            cited_text_preview=preview,
            citation_context=citation_context,
            rag_claim_id=claim.rag_claim_id,
            session_id=claim.session_id,
            created_at=utcnow_naive(),
        )
