from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.ids import new_retrieval_result_id
from db.models import RetrievalResultModel
from schemas.retrieval_schema import RetrievalResult, RetrievedItem


class RetrievalResultRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, result: RetrievalResult) -> RetrievalResult:
        model = RetrievalResultModel(
            result_id=new_retrieval_result_id(),
            query_id=result.query_id,
            purpose=result.purpose,
            retrieval_mode=result.retrieval_mode,
            items_json=[item.model_dump() for item in result.items],
            warnings_json=list(result.warnings),
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def list_by_query(self, query_id: str) -> list[RetrievalResult]:
        rows = self.db.scalars(
            select(RetrievalResultModel).where(RetrievalResultModel.query_id == query_id)
        ).all()
        return [self.to_schema(r) for r in rows]

    @staticmethod
    def to_schema(model: RetrievalResultModel) -> RetrievalResult:
        items = [RetrievedItem.model_validate(it) for it in (model.items_json or [])]
        return RetrievalResult(
            query_id=model.query_id,
            purpose=model.purpose,  # type: ignore[arg-type]
            items=items,
            retrieval_mode=model.retrieval_mode,  # type: ignore[arg-type]
            warnings=list(model.warnings_json or []),
            created_at=model.created_at,
        )
