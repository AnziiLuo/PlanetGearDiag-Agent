"""阶段四 推理工具单元测试。

覆盖:
- evidence_to_hypothesis_mapper.adjust_strength_by_context 的折扣行为
- next_question_generator.generate_next_questions 至少能输出空列表
- next_best_action_recommender.recommend_action 在缺 tachometer 时的阻塞

注:``core.scoring`` 已在 PR 2.1 删除（生产代码统一改用
``hypothesis_validation.confidence_calibrator``），因此原本覆盖
``clamp01 / score_to_confidence_level / downgrade / upgrade`` 的 4 个
test case 一并清除。
"""
from __future__ import annotations

from reasoning.evidence_to_hypothesis_mapper import (
    adjust_strength_by_context,
    map_evidence_to_hypotheses,
)
from reasoning.next_best_action_recommender import recommend_action
from reasoning.next_question_generator import generate_next_questions
from schemas.evidence_schema import EvidenceObject
from schemas.hypothesis_schema import HypothesisState
from schemas.next_question_schema import NextDiagnosticQuestion


def test_adjust_strength_by_context_envelope_unknown_band() -> None:
    evidence = EvidenceObject(
        evidence_id="EV1",
        session_id="DS1",
        evidence_type="envelope_periodic_impulse",
        method="envelope_spectrum",
        confidence_hint=0.8,
        observed={"band_source": "unknown"},
    )
    base = 0.9
    adjusted = adjust_strength_by_context(evidence=evidence, base_strength=base, quality_state={})
    assert adjusted < base


def test_map_evidence_caps_specific_fault_strength() -> None:
    evidence = EvidenceObject(
        evidence_id="EV2",
        session_id="DS1",
        evidence_type="gmf_sideband_pattern",
        method="gmf_sideband_detector",
        confidence_hint=0.9,
    )
    result = map_evidence_to_hypotheses(evidence, quality_state={})
    # 对具体故障的支持强度应被压到 0.35 上限
    for support in result["supports"]:
        if support["hypothesis"] in {"sun_gear_local_fault", "ring_gear_local_fault", "planet_gear_local_fault"}:
            assert support["strength"] <= 0.35 + 1e-6


def test_generate_next_questions_returns_list() -> None:
    hypothesis = HypothesisState(
        hypothesis_id="H1",
        session_id="DS1",
        name="planet_gear_local_fault",
        description="planet local fault",
        prior=0.1,
        current_score=0.5,
        confidence_level="medium",
        missing_evidence=["order-domain verification", "multi-segment repeatability"],
    )
    questions = generate_next_questions("DS1", [hypothesis], max_questions=5)
    assert isinstance(questions, list)


def test_recommend_action_blocks_when_no_tachometer() -> None:
    question = NextDiagnosticQuestion(
        question_id="DQ1",
        session_id="DS1",
        question_text="包络/PSD 中的周期峰是否在阶次域中仍然稳定?",
        question_type="order_domain_verification",
        related_hypotheses=["planet_gear_local_fault"],
        expected_information_gain=0.8,
        priority=0.7,
        suggested_skills=["tach_preprocessor", "order_envelope_spectrum"],
    )
    action = recommend_action(question, tachometer_available=False)
    assert action["precondition_status"] == "blocked"
    assert any("tachometer" in issue.lower() for issue in action["blocking_issues"])
