"""阶段六 b: NotebookLM chat 审计记录 repository。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import NotebookLMChatModel
from schemas.notebooklm_schema import InlineCitation, NotebookLMChat


class NotebookLMChatRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, record: NotebookLMChat) -> NotebookLMChat:
        model = NotebookLMChatModel(
            chat_id=record.chat_id,
            thread_id=record.thread_id,
            notebook_id=record.notebook_id,
            session_id=record.session_id,
            agent_run_id=record.agent_run_id,
            agent_step_id=record.agent_step_id,
            purpose=record.purpose,
            query_text=record.query_text,
            queried_source_ids=list(record.queried_source_ids),
            answer_text=record.answer_text,
            inline_citations=[c.model_dump() for c in record.inline_citations],
            pseudo_chunk_ids=list(record.pseudo_chunk_ids),
            cache_hit=record.cache_hit,
            error=record.error,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, chat_id: str) -> NotebookLMChat | None:
        model = self.db.get(NotebookLMChatModel, chat_id)
        return None if model is None else self.to_schema(model)

    def list_by_session(self, session_id: str) -> list[NotebookLMChat]:
        rows = self.db.scalars(
            select(NotebookLMChatModel)
            .where(NotebookLMChatModel.session_id == session_id)
            .order_by(NotebookLMChatModel.created_at.desc())
        ).all()
        return [self.to_schema(r) for r in rows]

    def list_by_notebook(self, notebook_id: str, *, limit: int = 100) -> list[NotebookLMChat]:
        rows = self.db.scalars(
            select(NotebookLMChatModel)
            .where(NotebookLMChatModel.notebook_id == notebook_id)
            .order_by(NotebookLMChatModel.created_at.desc())
            .limit(limit)
        ).all()
        return [self.to_schema(r) for r in rows]

    @staticmethod
    def to_schema(model: NotebookLMChatModel) -> NotebookLMChat:
        return NotebookLMChat(
            chat_id=model.chat_id,
            thread_id=model.thread_id,
            notebook_id=model.notebook_id,
            session_id=model.session_id,
            agent_run_id=model.agent_run_id,
            agent_step_id=model.agent_step_id,
            purpose=model.purpose,
            query_text=model.query_text,
            queried_source_ids=list(model.queried_source_ids or []),
            answer_text=model.answer_text or "",
            inline_citations=[InlineCitation.model_validate(c) for c in (model.inline_citations or [])],
            pseudo_chunk_ids=list(model.pseudo_chunk_ids or []),
            cache_hit=model.cache_hit,
            error=model.error,
            created_at=model.created_at,
        )
