from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import RetrievalQueryModel
from schemas.retrieval_schema import RetrievalQuery


class RetrievalQueryRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, query: RetrievalQuery) -> RetrievalQuery:
        model = RetrievalQueryModel(
            query_id=query.query_id,
            session_id=query.session_id,
            agent_run_id=query.agent_run_id,
            agent_step_id=query.agent_step_id,
            purpose=query.purpose,
            query_text=query.query_text,
            expanded_queries_json=list(query.expanded_queries),
            metadata_filters_json=dict(query.metadata_filters),
            top_k=query.top_k,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def list_by_session(self, session_id: str) -> list[RetrievalQuery]:
        rows = self.db.scalars(
            select(RetrievalQueryModel).where(RetrievalQueryModel.session_id == session_id)
        ).all()
        return [self.to_schema(r) for r in rows]

    def get(self, query_id: str) -> RetrievalQuery | None:
        model = self.db.get(RetrievalQueryModel, query_id)
        if model is None:
            return None
        return self.to_schema(model)

    @staticmethod
    def to_schema(model: RetrievalQueryModel) -> RetrievalQuery:
        return RetrievalQuery(
            query_id=model.query_id,
            session_id=model.session_id,
            agent_run_id=model.agent_run_id,
            agent_step_id=model.agent_step_id,
            purpose=model.purpose,  # type: ignore[arg-type]
            query_text=model.query_text,
            expanded_queries=list(model.expanded_queries_json or []),
            metadata_filters=dict(model.metadata_filters_json or {}),
            top_k=model.top_k,
            created_at=model.created_at,
        )
