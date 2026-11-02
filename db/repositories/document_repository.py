from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import DocumentModel
from schemas.document_schema import DocumentMetadata, DocumentRecord


class DocumentRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, record: DocumentRecord) -> DocumentRecord:
        model = DocumentModel(
            document_id=record.document_id,
            filename=record.filename,
            file_uri=record.file_uri,
            file_hash=record.file_hash,
            document_type=record.document_type,
            metadata_json=record.metadata.model_dump(),
            parse_status=record.parse_status,
            chunk_status=record.chunk_status,
            embedding_status=record.embedding_status,
            page_count=record.page_count,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, document_id: str) -> DocumentRecord | None:
        model = self.db.get(DocumentModel, document_id)
        if model is None:
            return None
        return self.to_schema(model)

    def get_by_hash(self, file_hash: str) -> DocumentRecord | None:
        row = self.db.scalars(
            select(DocumentModel).where(DocumentModel.file_hash == file_hash)
        ).first()
        if row is None:
            return None
        return self.to_schema(row)

    def list_all(self) -> list[DocumentRecord]:
        rows = self.db.scalars(select(DocumentModel)).all()
        return [self.to_schema(r) for r in rows]

    def update_status(
        self,
        document_id: str,
        *,
        parse_status: str | None = None,
        chunk_status: str | None = None,
        embedding_status: str | None = None,
        page_count: int | None = None,
    ) -> DocumentRecord | None:
        model = self.db.get(DocumentModel, document_id)
        if model is None:
            return None
        if parse_status is not None:
            model.parse_status = parse_status
        if chunk_status is not None:
            model.chunk_status = chunk_status
        if embedding_status is not None:
            model.embedding_status = embedding_status
        if page_count is not None:
            model.page_count = page_count
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def delete(self, document_id: str) -> bool:
        model = self.db.get(DocumentModel, document_id)
        if model is None:
            return False
        self.db.delete(model)
        self.db.commit()
        return True

    @staticmethod
    def to_schema(model: DocumentModel) -> DocumentRecord:
        metadata = DocumentMetadata.model_validate(model.metadata_json or {})
        return DocumentRecord(
            document_id=model.document_id,
            filename=model.filename,
            file_uri=model.file_uri,
            file_hash=model.file_hash,
            document_type=model.document_type,  # type: ignore[arg-type]
            metadata=metadata,
            parse_status=model.parse_status,  # type: ignore[arg-type]
            chunk_status=model.chunk_status,  # type: ignore[arg-type]
            embedding_status=model.embedding_status,  # type: ignore[arg-type]
            page_count=model.page_count,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
