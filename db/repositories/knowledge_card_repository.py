from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import KnowledgeCardModel


CardLike = Any


class KnowledgeCardRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, card: CardLike) -> dict:
        title = self._extract_title(card)
        model = KnowledgeCardModel(
            card_id=card.card_id,
            card_type=card.card_type,
            document_id=getattr(card, "document_id", None),
            title_or_name=title,
            card_json=card.model_dump(mode="json"),
            metadata_json={},
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_dict(model)

    def create_many(self, cards: list[CardLike]) -> list[dict]:
        if not cards:
            return []
        models = [
            KnowledgeCardModel(
                card_id=c.card_id,
                card_type=c.card_type,
                document_id=getattr(c, "document_id", None),
                title_or_name=self._extract_title(c),
                card_json=c.model_dump(mode="json"),
            )
            for c in cards
        ]
        self.db.add_all(models)
        self.db.commit()
        for m in models:
            self.db.refresh(m)
        return [self.to_dict(m) for m in models]

    def list_by_type(self, card_type: str) -> list[dict]:
        rows = self.db.scalars(
            select(KnowledgeCardModel).where(KnowledgeCardModel.card_type == card_type)
        ).all()
        return [self.to_dict(r) for r in rows]

    def list_by_document(self, document_id: str) -> list[dict]:
        rows = self.db.scalars(
            select(KnowledgeCardModel).where(KnowledgeCardModel.document_id == document_id)
        ).all()
        return [self.to_dict(r) for r in rows]

    def list_all(self) -> list[dict]:
        rows = self.db.scalars(select(KnowledgeCardModel)).all()
        return [self.to_dict(r) for r in rows]

    def get(self, card_id: str) -> dict | None:
        model = self.db.get(KnowledgeCardModel, card_id)
        if model is None:
            return None
        return self.to_dict(model)

    @staticmethod
    def _extract_title(card: CardLike) -> str:
        for attr in ("title", "method_name", "fault_type", "formula_name", "case_id"):
            value = getattr(card, attr, None)
            if value:
                return str(value)
        return getattr(card, "card_id", "untitled_card")

    @staticmethod
    def to_dict(model: KnowledgeCardModel) -> dict:
        return {
            "card_id": model.card_id,
            "card_type": model.card_type,
            "document_id": model.document_id,
            "title_or_name": model.title_or_name,
            "card_json": model.card_json or {},
            "metadata_json": model.metadata_json or {},
            "created_at": model.created_at,
        }
