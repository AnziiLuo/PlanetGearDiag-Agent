from __future__ import annotations

from db.repositories.knowledge_card_repository import KnowledgeCardRepository
from schemas.retrieval_schema import RetrievedItem


class CaseRetriever:
    """Retrieves CaseCard rows matching observed feature signatures."""

    def __init__(self, card_repo: KnowledgeCardRepository) -> None:
        self.card_repo = card_repo

    def retrieve(
        self,
        current_features: list[str],
        operating_condition: str | None = None,
        top_k: int = 5,
    ) -> list[RetrievedItem]:
        rows = self.card_repo.list_by_type("case_card")
        feature_set = {self._norm(f) for f in current_features if f}
        scored: list[tuple[float, dict, list[str], list[str]]] = []
        for row in rows:
            card_json = row.get("card_json") or {}
            observed = [self._norm(f) for f in (card_json.get("observed_features") or [])]
            if not observed:
                continue
            matched = list(feature_set.intersection(observed))
            if not matched:
                continue
            score = len(matched) / max(len(feature_set), 1)
            if operating_condition and card_json.get("operating_condition") == operating_condition:
                score += 0.10
            differences = [f for f in observed if f not in feature_set]
            scored.append((score, card_json, matched, differences))

        scored.sort(key=lambda x: x[0], reverse=True)
        items: list[RetrievedItem] = []
        for score, card_json, matched, differences in scored[:top_k]:
            items.append(
                RetrievedItem(
                    item_id=card_json.get("card_id", ""),
                    item_type="case_card",
                    card_id=card_json.get("card_id"),
                    document_id=(card_json.get("source_document_ids") or [None])[0],
                    text=" | ".join(card_json.get("observed_features") or []),
                    metadata={
                        "matched_features": matched,
                        "differences": differences,
                        **card_json,
                    },
                    final_score=min(1.0, score),
                )
            )
        return items

    @staticmethod
    def _norm(text: str) -> str:
        return (text or "").strip().lower()
