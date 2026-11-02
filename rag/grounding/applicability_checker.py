from __future__ import annotations

from schemas.rag_claim_schema import ApplicabilityAssessment
from schemas.retrieval_schema import RetrievedItem


class ApplicabilityChecker:
    """阶段六:检索条目对当前诊断上下文的"适用性"评估器。

    立场(规划 14.2 / 22.2 节):
    - 阶段 6 严禁把不匹配的论文当真理。本类把 asset_type / operating_condition /
      method / signal_type / fault_type 五维 *软* 比对一遍,不匹配的项直接给
      mismatch_reason,并对 final_score 做线性扣分;
    - 只做规则比对,绝不调用 LLM,保证可解释、可重放;
    - 输出 ``ApplicabilityAssessment`` 结构,落库到 ``rag_claims.applicability``。

    参数:
    - ``mismatch_penalty``: 每个 mismatch 维度的扣分,默认 0.15;
    - ``match_bonus``    : 每个匹配维度的加分,默认 0.10。
    """

    def __init__(self, mismatch_penalty: float = 0.15, match_bonus: float = 0.10) -> None:
        self.mismatch_penalty = mismatch_penalty
        self.match_bonus = match_bonus

    def assess(
        self,
        item: RetrievedItem,
        session_context: dict | None,
        method_name: str | None = None,
    ) -> ApplicabilityAssessment:
        session_context = session_context or {}
        metadata = item.metadata or {}

        notes: list[str] = []
        mismatch_reasons: list[str] = []

        asset_match = self._match(
            session_context.get("asset_type"),
            metadata.get("asset_types"),
            "asset_type_mismatch",
            mismatch_reasons,
        )
        speed_state = (session_context.get("quality_state") or {}).get("speed_condition")
        condition_match = self._match(
            speed_state,
            metadata.get("operating_conditions"),
            "operating_condition_mismatch",
            mismatch_reasons,
        )
        method_match = self._match(
            method_name,
            metadata.get("methods"),
            "method_mismatch",
            mismatch_reasons,
        )
        signal_match = self._match(
            (session_context.get("signal_types") or [None])[0] if session_context.get("signal_types") else None,
            metadata.get("signal_types"),
            "signal_type_mismatch",
            mismatch_reasons,
        )
        fault_match = self._match(
            session_context.get("focused_fault_type"),
            metadata.get("fault_types"),
            "fault_type_mismatch",
            mismatch_reasons,
        )

        score = item.final_score
        for is_match in (asset_match, condition_match, method_match, signal_match, fault_match):
            if is_match is True:
                score += self.match_bonus
        if mismatch_reasons:
            score -= self.mismatch_penalty * len(mismatch_reasons)

        score = max(0.0, min(1.0, score))

        if metadata.get("evidence_level") == "simulation":
            notes.append("source_is_simulation_only")

        return ApplicabilityAssessment(
            asset_type_match=asset_match,
            operating_condition_match=condition_match,
            method_match=method_match,
            signal_type_match=signal_match,
            fault_type_match=fault_match,
            applicability_score=score,
            mismatch_reasons=mismatch_reasons,
            notes=notes,
        )

    @staticmethod
    def _match(target, candidates, mismatch_label: str, mismatch_reasons: list[str]) -> bool | None:
        if target is None or not candidates:
            return None
        if target in candidates:
            return True
        mismatch_reasons.append(mismatch_label)
        return False
