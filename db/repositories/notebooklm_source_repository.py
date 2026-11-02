"""阶段六 b: NotebookLM source ↔ document 映射 repository。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import NotebookLMSourceModel
from schemas.notebooklm_schema import NotebookLMSource


class NotebookLMSourceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, record: NotebookLMSource) -> NotebookLMSource:
        model = NotebookLMSourceModel(
            source_id=record.source_id,
            notebook_id=record.notebook_id,
            document_id=record.document_id,
            source_kind=record.source_kind,
            original_uri=record.original_uri,
            title=record.title,
            summary=record.summary,
            upload_status=record.upload_status,
            error_message=record.error_message,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, source_id: str) -> NotebookLMSource | None:
        model = self.db.get(NotebookLMSourceModel, source_id)
        return None if model is None else self.to_schema(model)

    def get_by_document(self, document_id: str) -> NotebookLMSource | None:
        row = self.db.scalars(
            select(NotebookLMSourceModel)
            .where(NotebookLMSourceModel.document_id == document_id)
        ).first()
        return None if row is None else self.to_schema(row)

    def list_by_notebook(self, notebook_id: str) -> list[NotebookLMSource]:
        rows = self.db.scalars(
            select(NotebookLMSourceModel)
            .where(NotebookLMSourceModel.notebook_id == notebook_id)
            .order_by(NotebookLMSourceModel.created_at.desc())
        ).all()
        return [self.to_schema(r) for r in rows]

    def list_by_documents(self, document_ids: list[str]) -> list[NotebookLMSource]:
        if not document_ids:
            return []
        rows = self.db.scalars(
            select(NotebookLMSourceModel)
            .where(NotebookLMSourceModel.document_id.in_(document_ids))
        ).all()
        return [self.to_schema(r) for r in rows]

    def update_summary(self, source_id: str, summary: str) -> None:
        model = self.db.get(NotebookLMSourceModel, source_id)
        if model is None:
            return
        model.summary = summary
        self.db.commit()

    def update_status(self, source_id: str, *, upload_status: str, error_message: str | None = None) -> None:
        model = self.db.get(NotebookLMSourceModel, source_id)
        if model is None:
            return
        model.upload_status = upload_status
        if error_message is not None:
            model.error_message = error_message
        self.db.commit()

    def delete(self, source_id: str) -> bool:
        model = self.db.get(NotebookLMSourceModel, source_id)
        if model is None:
            return False
        self.db.delete(model)
        self.db.commit()
        return True

    @staticmethod
    def to_schema(model: NotebookLMSourceModel) -> NotebookLMSource:
        return NotebookLMSource(
            source_id=model.source_id,
            notebook_id=model.notebook_id,
            document_id=model.document_id,
            source_kind=model.source_kind,  # type: ignore[arg-type]
            original_uri=model.original_uri,
            title=model.title,
            summary=model.summary,
            upload_status=model.upload_status,  # type: ignore[arg-type]
            error_message=model.error_message,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
