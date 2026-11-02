from __future__ import annotations

from db.repositories.knowledge_card_repository import KnowledgeCardRepository
from schemas.retrieval_schema import RetrievedItem


class FormulaRetriever:
    """Look up formula cards by name or asset type."""

    def __init__(self, card_repo: KnowledgeCardRepository) -> None:
        self.card_repo = card_repo

    def retrieve(self, formula_name: str | None, asset_type: str | None = None, top_k: int = 5) -> list[RetrievedItem]:
        rows = self.card_repo.list_by_type("formula_card")
        items: list[RetrievedItem] = []
        target_name = (formula_name or "").lower()
        for row in rows:
            card_json = row.get("card_json") or {}
            current_name = str(card_json.get("formula_name", "")).lower()
            score = 0.5
            if target_name and target_name in current_name:
                score = 0.95
            elif target_name and current_name in target_name:
                score = 0.85
            if asset_type and card_json.get("asset_type") == asset_type:
                score += 0.05
            items.append(
                RetrievedItem(
                    item_id=row["card_id"],
                    item_type="formula_card",
                    card_id=row["card_id"],
                    document_id=(card_json.get("source_document_ids") or [None])[0],
                    text=str(card_json.get("formula_text", "")),
                    metadata=card_json,
                    final_score=min(1.0, score),
                )
            )
        items.sort(key=lambda it: it.final_score, reverse=True)
        return items[:top_k]
