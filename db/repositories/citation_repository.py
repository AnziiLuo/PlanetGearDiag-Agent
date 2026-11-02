from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import CitationModel
from schemas.citation_schema import CitationRecord


class CitationRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, citation: CitationRecord) -> CitationRecord:
        model = CitationModel(
            citation_id=citation.citation_id,
            session_id=citation.session_id,
            rag_claim_id=citation.rag_claim_id,
            source_document_id=citation.source_document_id,
            source_chunk_id=citation.source_chunk_id,
            source_card_id=citation.source_card_id,
            citation_json=citation.model_dump(mode="json"),
            citation_context=citation.citation_context,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def list_by_session(self, session_id: str) -> list[CitationRecord]:
        rows = self.db.scalars(
            select(CitationModel).where(CitationModel.session_id == session_id)
        ).all()
        return [self.to_schema(r) for r in rows]

    def get(self, citation_id: str) -> CitationRecord | None:
        model = self.db.get(CitationModel, citation_id)
        if model is None:
            return None
        return self.to_schema(model)

    @staticmethod
    def to_schema(model: CitationModel) -> CitationRecord:
        return CitationRecord.model_validate(model.citation_json)
