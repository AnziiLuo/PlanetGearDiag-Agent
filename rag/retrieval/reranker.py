from __future__ import annotations

from typing import Any

from schemas.retrieval_schema import RetrievedItem


class RuleBasedReranker:
    """阶段六:基于元数据匹配的规则版 reranker。

    立场(规划 13.6 节):
    - 阶段 6 不引入 cross-encoder 依赖,先用规则版,可解释、可重放;
    - 加分项: asset_type / operating_condition / method / signal / fault 与当前
      session 一致;
    - 减分项: evidence_level=simulation 或匹配维度 mismatch;
    - 每个阶段都可以独立调系数,而不影响向量/BM25 检索。
    """

    def __init__(
        self,
        asset_bonus: float = 0.10,
        operating_bonus: float = 0.08,
        method_bonus: float = 0.07,
        signal_bonus: float = 0.05,
        fault_bonus: float = 0.05,
        evidence_bonuses: dict[str, float] | None = None,
        mismatch_penalty: float = 0.07,
    ) -> None:
        self.asset_bonus = asset_bonus
        self.operating_bonus = operating_bonus
        self.method_bonus = method_bonus
        self.signal_bonus = signal_bonus
        self.fault_bonus = fault_bonus
        self.evidence_bonuses = evidence_bonuses or {
            "industrial_case": 0.08,
            "lab_seeded_fault": 0.04,
            "review": 0.02,
            "simulation": -0.05,
        }
        self.mismatch_penalty = mismatch_penalty

    def rerank(
        self,
        items: list[RetrievedItem],
        session_context: dict | None,
        purpose: str,
    ) -> list[RetrievedItem]:
        session_context = session_context or {}
        asset_type = session_context.get("asset_type")
        speed_condition = (session_context.get("quality_state") or {}).get("speed_condition")
        method_name = session_context.get("selected_skill_name")
        for item in items:
            metadata = item.metadata or {}
            score = item.final_score
            mismatches = 0

            score, hit_asset = self._adjust(score, asset_type, metadata.get("asset_types") or [], self.asset_bonus)
            if asset_type and not hit_asset and metadata.get("asset_types"):
                mismatches += 1
            score, hit_speed = self._adjust(score, speed_condition, metadata.get("operating_conditions") or [], self.operating_bonus)
            if speed_condition and not hit_speed and metadata.get("operating_conditions"):
                mismatches += 1
            score, hit_method = self._adjust(score, method_name, metadata.get("methods") or [], self.method_bonus)
            if method_name and not hit_method and metadata.get("methods"):
                mismatches += 1

            evidence_level = metadata.get("evidence_level") or metadata.get("validated_on")
            if isinstance(evidence_level, str):
                score += self.evidence_bonuses.get(evidence_level, 0.0)

            if mismatches:
                score -= self.mismatch_penalty * mismatches

            item.rerank_score = max(0.0, min(1.0, score))
            item.final_score = item.rerank_score

        items.sort(key=lambda it: it.final_score, reverse=True)
        return items

    @staticmethod
    def _adjust(score: float, target: Any, candidates: list[Any], bonus: float) -> tuple[float, bool]:
        if not target or not candidates:
            return score, False
        if target in candidates:
            return score + bonus, True
        return score, False
