"""阶段 2 skill：``SegmentQualityRankerSkill``。

诊断意图：根据上游 saturation/missing/stationarity 检查的输出，给当前 signal 推荐
*可用分段*。阶段 2 简化为只产 1 个段（覆盖整段时长），阶段 3+ 才会做精细切分。

打分规则（参考《阶段二规划.md》10.8）::

    quality_score = 1.0
                  - 0.5 * saturation_flag      # 饱和惩罚最重
                  - missing_ratio (capped 0.4) # 缺失比例线性扣分

    if stationarity == "non_stationary":
        recommended_for = ["time_frequency_domain", "order_domain"]
    else:
        recommended_for = ["frequency_domain", "envelope_domain"]
"""
from __future__ import annotations

from core.ids import new_evidence_id, new_segment_id
from data.preprocessing.segmentation import build_single_segment
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class SegmentQualityRankerSkill(BaseSkill):
    action_card = SkillActionCard(
        name="segment_quality_ranker",
        description="Produce usable segment recommendations for downstream analysis.",
        diagnostic_intents=["rank_signal_segments"],
        evidence_targets=["usable_segments"],
        required_inputs=["signal_id"],
        outputs=["segments"],
        does_not_prove=["gear_fault", "best_analysis_method"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        signal = context.repositories["signal_repository"].get(str(parameters["signal_id"]))
        # 上游 quality skill 的输出由 QualityAgent 在调用 segment_ranker 时显式传入
        stationarity = parameters.get("stationarity_level", "unknown")
        saturation_flag = bool(parameters.get("saturation_flag", False))
        missing_ratio = float(parameters.get("missing_ratio", 0.0))

        # ---- 评分 ---------------------------------------------------------
        score = 1.0
        score -= 0.5 if saturation_flag else 0.0
        score -= min(missing_ratio, 0.4)

        # ---- 推荐分析域 ---------------------------------------------------
        if stationarity == "non_stationary":
            # 非平稳 → 必须时频 / 阶次域
            recommended = ["time_frequency_domain", "order_domain"]
        else:
            recommended = ["frequency_domain", "envelope_domain"]

        # ---- 产生单个 SignalSegment ---------------------------------------
        segment = build_single_segment(
            segment_id=new_segment_id(),
            session_id=context.session_id,
            signal_id=signal.signal_id,
            duration_sec=signal.duration_sec,
            quality_score=max(score, 0.0),
            recommended_for=recommended,
            warnings=[] if score > 0.5 else ["Low segment quality score; verify acquisition conditions."],
        )
        output = {"segments": [segment.model_dump(mode="json")]}

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="usable_segments",
            method=self.action_card.name,
            confidence_hint=0.75,
            observed=output,
            supports=[EvidenceSupport(hypothesis="usable_segment_available", support_strength=max(score, 0.0))],
            does_not_prove=self.action_card.does_not_prove,
            limitations=["Stage2 segment ranking is a coarse eligibility score, not a diagnosis or final method choice."],
            assumptions=[],
            quality_flags=["segment_ranked"],
            recommended_next_questions=["Do downstream tools have preconditions incompatible with the current contraindications?"],
        )
        return SkillResult(output=output, evidences=[evidence])
