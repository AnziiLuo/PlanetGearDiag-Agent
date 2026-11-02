from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import RAGClaimModel
from schemas.rag_claim_schema import RAGClaim


class RAGClaimRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, claim: RAGClaim) -> RAGClaim:
        model = RAGClaimModel(
            rag_claim_id=claim.rag_claim_id,
            session_id=claim.session_id,
            agent_run_id=claim.agent_run_id,
            agent_step_id=claim.agent_step_id,
            claim_type=claim.claim_type,
            claim_text=claim.claim_text,
            claim_json=claim.model_dump(mode="json"),
            confidence=claim.confidence,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def create_many(self, claims: list[RAGClaim]) -> list[RAGClaim]:
        if not claims:
            return []
        models = [
            RAGClaimModel(
                rag_claim_id=c.rag_claim_id,
                session_id=c.session_id,
                agent_run_id=c.agent_run_id,
                agent_step_id=c.agent_step_id,
                claim_type=c.claim_type,
                claim_text=c.claim_text,
                claim_json=c.model_dump(mode="json"),
                confidence=c.confidence,
            )
            for c in claims
        ]
        self.db.add_all(models)
        self.db.commit()
        for m in models:
            self.db.refresh(m)
        return [self.to_schema(m) for m in models]

    def list_by_session(self, session_id: str) -> list[RAGClaim]:
        rows = self.db.scalars(
            select(RAGClaimModel).where(RAGClaimModel.session_id == session_id)
        ).all()
        return [self.to_schema(r) for r in rows]

    def list_by_run(self, agent_run_id: str) -> list[RAGClaim]:
        rows = self.db.scalars(
            select(RAGClaimModel).where(RAGClaimModel.agent_run_id == agent_run_id)
        ).all()
        return [self.to_schema(r) for r in rows]

    def get(self, rag_claim_id: str) -> RAGClaim | None:
        model = self.db.get(RAGClaimModel, rag_claim_id)
        if model is None:
            return None
        return self.to_schema(model)

    @staticmethod
    def to_schema(model: RAGClaimModel) -> RAGClaim:
        return RAGClaim.model_validate(model.claim_json)
