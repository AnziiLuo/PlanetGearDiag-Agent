from __future__ import annotations

import json
from copy import deepcopy

from core.ids import new_chunk_id
from rag.chunking.base_chunker import BaseChunker, approximate_token_count, utcnow_naive
from schemas.chunk_schema import DocumentChunk


class CaseChunker(BaseChunker):
    """Turns a structured case record into a single ``case`` chunk.

    Unlike text-document chunkers, this one operates off the ``case_record``
    dict produced by ``CaseRecordLoader``. The full record is preserved in
    metadata so downstream CaseCard builders can read it.
    """

    def chunk(self, document_id: str, text: str, metadata: dict | None = None) -> list[DocumentChunk]:
        metadata = metadata or {}
        record = metadata.get("case_record")
        if not record:
            return []
        text_repr = text or json.dumps(record, ensure_ascii=False)
        chunk = DocumentChunk(
            chunk_id=new_chunk_id(),
            document_id=document_id,
            chunk_type="case",
            text=text_repr,
            token_count=approximate_token_count(text_repr),
            metadata=deepcopy(metadata),
            created_at=utcnow_naive(),
        )
        return [chunk]
