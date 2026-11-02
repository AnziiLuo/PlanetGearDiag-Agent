"""阶段六 b: NotebookLM Notebook repository。

只做 CRUD,不接 NotebookLM client(那是 ``NotebookManager`` 的事)。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import NotebookLMNotebookModel
from schemas.notebooklm_schema import NotebookLMNotebook


class NotebookLMNotebookRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, record: NotebookLMNotebook) -> NotebookLMNotebook:
        model = NotebookLMNotebookModel(
            notebook_id=record.notebook_id,
            name=record.name,
            mode=record.mode,
            session_id=record.session_id,
            source_count=record.source_count,
            ttl_expires_at=record.ttl_expires_at,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, notebook_id: str) -> NotebookLMNotebook | None:
        model = self.db.get(NotebookLMNotebookModel, notebook_id)
        return None if model is None else self.to_schema(model)

    def get_shared(self, name: str) -> NotebookLMNotebook | None:
        """按 (mode='shared', name=...) 查找共享 notebook。"""
        row = self.db.scalars(
            select(NotebookLMNotebookModel)
            .where(NotebookLMNotebookModel.mode == "shared")
            .where(NotebookLMNotebookModel.name == name)
        ).first()
        return None if row is None else self.to_schema(row)

    def get_by_session(self, session_id: str) -> NotebookLMNotebook | None:
        row = self.db.scalars(
            select(NotebookLMNotebookModel)
            .where(NotebookLMNotebookModel.session_id == session_id)
        ).first()
        return None if row is None else self.to_schema(row)

    def list_all(self) -> list[NotebookLMNotebook]:
        rows = self.db.scalars(select(NotebookLMNotebookModel)).all()
        return [self.to_schema(r) for r in rows]

    def increment_source_count(self, notebook_id: str, delta: int = 1) -> None:
        """source 同步后更新计数,UI 仅作展示用。"""
        model = self.db.get(NotebookLMNotebookModel, notebook_id)
        if model is None:
            return
        model.source_count = max(0, (model.source_count or 0) + delta)
        self.db.commit()

    def delete(self, notebook_id: str) -> bool:
        model = self.db.get(NotebookLMNotebookModel, notebook_id)
        if model is None:
            return False
        self.db.delete(model)
        self.db.commit()
        return True

    @staticmethod
    def to_schema(model: NotebookLMNotebookModel) -> NotebookLMNotebook:
        return NotebookLMNotebook(
            notebook_id=model.notebook_id,
            name=model.name,
            mode=model.mode,  # type: ignore[arg-type]
            session_id=model.session_id,
            source_count=model.source_count,
            created_at=model.created_at,
            updated_at=model.updated_at,
            ttl_expires_at=model.ttl_expires_at,
        )
