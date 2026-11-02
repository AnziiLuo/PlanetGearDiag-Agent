from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import DocumentChunkModel
from schemas.chunk_schema import DocumentChunk


class ChunkRepository:
    def __init__(self, db: Session):
        self.db = db

    def create_many(self, chunks: list[DocumentChunk]) -> list[DocumentChunk]:
        models = [
            DocumentChunkModel(
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                chunk_type=c.chunk_type,
                section_title=c.section_title,
                text=c.text,
                token_count=c.token_count,
                page_start=c.page_start,
                page_end=c.page_end,
                metadata_json=c.metadata,
                embedding_id=c.embedding_id,
                bm25_indexed=c.bm25_indexed,
            )
            for c in chunks
        ]
        self.db.add_all(models)
        self.db.commit()
        for m in models:
            self.db.refresh(m)
        return [self.to_schema(m) for m in models]

    def list_by_document(self, document_id: str) -> list[DocumentChunk]:
        rows = self.db.scalars(
            select(DocumentChunkModel).where(DocumentChunkModel.document_id == document_id)
        ).all()
        return [self.to_schema(r) for r in rows]

    def list_filtered(self, filters: dict) -> list[DocumentChunk]:
        stmt = select(DocumentChunkModel)
        chunk_types = filters.get("chunk_types")
        if isinstance(chunk_types, list) and chunk_types:
            stmt = stmt.where(DocumentChunkModel.chunk_type.in_(chunk_types))
        rows = self.db.scalars(stmt).all()
        return [self.to_schema(r) for r in rows]

    def list_all(self) -> list[DocumentChunk]:
        rows = self.db.scalars(select(DocumentChunkModel)).all()
        return [self.to_schema(r) for r in rows]

    def get(self, chunk_id: str) -> DocumentChunk | None:
        model = self.db.get(DocumentChunkModel, chunk_id)
        if model is None:
            return None
        return self.to_schema(model)

    def attach_embedding(self, chunk_id: str, embedding_id: str) -> None:
        model = self.db.get(DocumentChunkModel, chunk_id)
        if model is None:
            return
        model.embedding_id = embedding_id
        self.db.commit()

    @staticmethod
    def to_schema(model: DocumentChunkModel) -> DocumentChunk:
        return DocumentChunk(
            chunk_id=model.chunk_id,
            document_id=model.document_id,
            chunk_type=model.chunk_type,  # type: ignore[arg-type]
            section_title=model.section_title,
            text=model.text,
            token_count=model.token_count,
            page_start=model.page_start,
            page_end=model.page_end,
            metadata=model.metadata_json or {},
            embedding_id=model.embedding_id,
            bm25_indexed=model.bm25_indexed,
            created_at=model.created_at,
        )
