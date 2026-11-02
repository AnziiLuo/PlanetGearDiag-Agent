"""阶段 7：引用路由（``/citations``）。

立场：列出 / 查询 ClaimGroundingAgent 维护的引用记录。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from rag.factory import RAGFactory

router = APIRouter(prefix="/api/citations", tags=["citations"])


@router.get("/{citation_id}")
def get_citation(citation_id: str, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    citation = factory.citation_repo.get(citation_id)
    if citation is None:
        raise HTTPException(status_code=404, detail="citation not found")
    return citation.model_dump(mode="json")


@router.get("/session/{session_id}")
def list_for_session(session_id: str, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    citations = factory.citation_repo.list_by_session(session_id)
    return {"citations": [c.model_dump(mode="json") for c in citations]}
