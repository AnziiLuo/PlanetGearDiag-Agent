"""阶段 7：claim 验证路由（``/claim_verification``）。

立场：调用 ClaimVerifierAgent 验证 claim 与 evidence / 文献的一致性。

阶段 5 PR 5.1：``verify`` POST 端点通过 ``@audit`` 装饰器写 ``audit_logs``。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app._audit_decorator import audit
from app.dependencies import db_dep
from rag.factory import RAGFactory

router = APIRouter(prefix="/api/claim-verification", tags=["claim_verification"])


class ClaimVerifyRequest(BaseModel):
    claim_text: str
    source_chunk_ids: list[str] = []
    rag_claim_id: str | None = None


@router.post("/verify")
@audit("claim_verified")
def verify(payload: ClaimVerifyRequest, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    source_texts: list[str] = []
    for chunk_id in payload.source_chunk_ids:
        chunk = factory.chunk_repo.get(chunk_id)
        if chunk is not None:
            source_texts.append(chunk.text)
    from rag.grounding.claim_verifier import ClaimVerifier
    result = ClaimVerifier().verify(
        claim_text=payload.claim_text,
        source_texts=source_texts,
        rag_claim_id=payload.rag_claim_id,
        source_ids=payload.source_chunk_ids,
    )
    persisted = factory.verification_repo.create(result)
    return persisted.model_dump(mode="json")


@router.get("/{verification_id}")
def get_verification(verification_id: str, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    record = factory.verification_repo.get(verification_id)
    if record is None:
        raise HTTPException(status_code=404, detail="verification not found")
    return record.model_dump(mode="json")
