"""阶段四：ReasoningState,推理状态汇总。

ReasoningStateAgent 通过本类生成 compact state(top_hypotheses / main_contradictions /
recommended_focus),供阶段 5 的 LLM Planner 使用。

阶段 4 第一版实现"从 HypothesisBoard + ContradictionRepository 提取并裁剪"
的逻辑,后续可以接入 RAG / Trajectory 等数据。
"""
from __future__ import annotations

from typing import Any

from schemas.hypothesis_schema import ContradictionRecord, HypothesisState
from schemas.reasoning_schema import ReasoningSummary


class ReasoningState:
    """阶段四 推理状态视图。"""

    def __init__(
        self,
        session_id: str,
        hypotheses: list[HypothesisState],
        contradictions: list[ContradictionRecord],
        blackboard_excerpt: dict[str, Any] | None = None,
    ) -> None:
        self.session_id = session_id
        self.hypotheses = hypotheses
        self.contradictions = contradictions
        self.blackboard_excerpt = blackboard_excerpt or {}

    def summary(self, top_k: int = 3) -> ReasoningSummary:
        """生成 compact 推理摘要,供下游 Planner 使用。"""
        ranked = sorted(self.hypotheses, key=lambda item: item.current_score, reverse=True)[:top_k]
        top_payload: list[dict[str, Any]] = []
        for item in ranked:
            top_payload.append(
                {
                    "name": item.name,
                    "score": item.current_score,
                    "confidence_level": item.confidence_level,
                    "support_count": len(item.supporting_evidence_ids),
                    "missing_evidence": list(item.missing_evidence)[:3],
                }
            )

        main_contradictions = [item.message for item in self.contradictions[:5]]
        recommended_focus = self._aggregate_recommended_focus(ranked)

        return ReasoningSummary(
            session_id=self.session_id,
            top_hypotheses=top_payload,
            main_contradictions=main_contradictions,
            recommended_focus=recommended_focus,
            blackboard_excerpt=self.blackboard_excerpt,
        )

    @staticmethod
    def _aggregate_recommended_focus(ranked_hypotheses: list[HypothesisState]) -> list[str]:
        """合并 top-k 假设的 next_best_questions / missing_evidence 作为 focus。"""
        focus: list[str] = []
        for hyp in ranked_hypotheses:
            for question in hyp.next_best_questions:
                if question not in focus:
                    focus.append(question)
            for missing in hyp.missing_evidence:
                token = f"补充证据: {missing}"
                if token not in focus:
                    focus.append(token)
        return focus[:8]
