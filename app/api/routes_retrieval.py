"""阶段 4：检索路由（``/retrieval``）。

立场：单纯检索接口（vector + bm25 + hybrid），不做 rerank。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from rag.factory import RAGFactory

router = APIRouter(prefix="/api/retrieval", tags=["retrieval"])


@router.get("/queries/{query_id}")
def get_query(query_id: str, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    query = factory.query_repo.get(query_id)
    if query is None:
        raise HTTPException(status_code=404, detail="query not found")
    return query.model_dump(mode="json")


@router.get("/session/{session_id}")
def list_for_session(session_id: str, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    queries = factory.query_repo.list_by_session(session_id)
    return {"queries": [q.model_dump(mode="json") for q in queries]}


@router.post("/debug")
def debug(payload: dict, db: Session = Depends(db_dep)) -> dict:
    """Echo-style debug endpoint that runs a one-off retrieval."""
    factory = RAGFactory(db)
    result = factory.retrieval_pipeline.run(
        purpose=payload.get("purpose", "general_literature"),
        query_text=payload.get("query_text", ""),
        session_context=payload.get("session_context") or {},
        top_k=int(payload.get("top_k", 5)),
    )
    return {
        "items": [it.model_dump() for it in result.items],
        "warnings": result.warnings,
    }
