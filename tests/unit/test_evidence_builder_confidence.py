"""M9 回归: build_evidence 的 confidence_hint 与 support_strength 解耦 (hint分析与修改.md)。

验证去掉评分中 confidence × support = s² 的无语义平方。
"""
from __future__ import annotations

from reasoning.hypothesis_score_calculator import calculate_support_score
from skills.evidence_builders.common import _DEFAULT_DIAGNOSTIC_CONFIDENCE, build_evidence


class _Ctx:
    """duck-typed SkillExecutionContext: build_evidence 只用 session_id。"""

    session_id = "DS_m9_test"


def _build(support_strength: float, confidence_hint=None):
    return build_evidence(
        context=_Ctx(),
        evidence_type="envelope_periodic_impulse",
        method="envelope_spectrum",
        observed={},
        support_hypothesis="planet_gear_local_fault",
        support_strength=support_strength,
        does_not_prove=["fault_severity"],
        limitations=["band-dependent"],
        recommended_next_questions=[],
        confidence_hint=confidence_hint,
    )


def test_confidence_decoupled_from_support_by_default():
    """M9: 未传 confidence_hint 时用质量基线, 不再等于 support_strength (去 s²)。"""
    ev = _build(support_strength=0.7)
    assert ev.confidence_hint == _DEFAULT_DIAGNOSTIC_CONFIDENCE
    assert ev.supports[0].support_strength == 0.7
    assert ev.confidence_hint != ev.supports[0].support_strength


def test_confidence_hint_explicit_value_used():
    """M9: 显式传 confidence_hint 时用传入值 (M10 动态化的接口); clamp 到 [0,1]。"""
    ev = _build(support_strength=0.9, confidence_hint=0.5)
    assert ev.confidence_hint == 0.5
    assert ev.supports[0].support_strength == 0.9
    assert _build(0.5, confidence_hint=1.5).confidence_hint == 1.0
    assert _build(0.5, confidence_hint=-0.2).confidence_hint == 0.0


def test_support_score_no_longer_squares():
    """M9: 单条贡献 = confidence_hint × support_strength × weight, 不再是 support²。"""
    ev = _build(support_strength=0.7, confidence_hint=0.5)
    # 解耦后: 0.5 × 0.7 × 1.0 = 0.35, 而非旧的 0.7² = 0.49
    assert abs(calculate_support_score(ev, 1.0) - 0.35) < 1e-9
