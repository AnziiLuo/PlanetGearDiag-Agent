"""阶段 4：知识卡片路由（``/knowledge_cards``）。

立场：KnowledgeExtractionAgent 输出的结构化知识卡片（method / formula / case）。

阶段 5 PR 5.1：``build`` POST 端点通过 ``@audit`` 装饰器写 ``audit_logs``。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app._audit_decorator import audit
from app.dependencies import db_dep
from rag.factory import RAGFactory

router = APIRouter(prefix="/api/knowledge-cards", tags=["knowledge_cards"])


@router.post("/build/{document_id}")
@audit("knowledge_cards_built")
def build_for_document(document_id: str, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    cards, warnings = factory.card_build_pipeline.run(document_id)
    return {
        "n_cards": len(cards),
        "warnings": warnings,
        "cards": [c.model_dump(mode="json") for c in cards],
    }


@router.get("")
def list_cards(card_type: str | None = None, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    rows = factory.card_repo.list_by_type(card_type) if card_type else factory.card_repo.list_all()
    return {"cards": [{"card_id": r["card_id"], "card_type": r["card_type"], "title_or_name": r["title_or_name"], "card_json": r["card_json"]} for r in rows]}


@router.get("/{card_id}")
def get_card(card_id: str, db: Session = Depends(db_dep)) -> dict:
    factory = RAGFactory(db)
    row = factory.card_repo.get(card_id)
    if row is None:
        raise HTTPException(status_code=404, detail="card not found")
    return {"card": row}
