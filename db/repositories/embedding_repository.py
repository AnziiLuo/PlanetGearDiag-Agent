from __future__ import annotations

from dataclasses import dataclass

import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import EmbeddingModel


@dataclass
class EmbeddingHit:
    embedding_id: str
    item_type: str
    item_id: str
    score: float
    embedding: list[float]


class EmbeddingRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        *,
        embedding_id: str,
        item_type: str,
        item_id: str,
        provider: str,
        model: str,
        embedding: list[float],
        metadata: dict | None = None,
    ) -> dict:
        record = EmbeddingModel(
            embedding_id=embedding_id,
            item_type=item_type,
            item_id=item_id,
            provider=provider,
            model=model,
            dim=len(embedding),
            embedding_json=list(embedding),
            metadata_json=metadata or {},
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return self.to_dict(record)

    def get_by_item(self, item_type: str, item_id: str) -> dict | None:
        row = self.db.scalars(
            select(EmbeddingModel).where(
                EmbeddingModel.item_type == item_type,
                EmbeddingModel.item_id == item_id,
            )
        ).first()
        if row is None:
            return None
        return self.to_dict(row)

    def list_all(self, item_type: str | None = None) -> list[dict]:
        stmt = select(EmbeddingModel)
        if item_type is not None:
            stmt = stmt.where(EmbeddingModel.item_type == item_type)
        rows = self.db.scalars(stmt).all()
        return [self.to_dict(r) for r in rows]

    def search_similar(
        self,
        query_vector: list[float],
        *,
        top_k: int = 16,
        item_type: str | None = None,
    ) -> list[EmbeddingHit]:
        rows = self.list_all(item_type=item_type)
        hits: list[EmbeddingHit] = []
        for r in rows:
            score = self._cosine(query_vector, r["embedding_json"])
            hits.append(
                EmbeddingHit(
                    embedding_id=r["embedding_id"],
                    item_type=r["item_type"],
                    item_id=r["item_id"],
                    score=score,
                    embedding=r["embedding_json"],
                )
            )
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]

    @staticmethod
    def to_dict(model: EmbeddingModel) -> dict:
        return {
            "embedding_id": model.embedding_id,
            "item_type": model.item_type,
            "item_id": model.item_id,
            "provider": model.provider,
            "model": model.model,
            "dim": model.dim,
            "embedding_json": model.embedding_json or [],
            "metadata_json": model.metadata_json or {},
            "created_at": model.created_at,
        }

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        if not a or not b or len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(y * y for y in b))
        if norm_a < 1e-12 or norm_b < 1e-12:
            return 0.0
        return dot / (norm_a * norm_b)
