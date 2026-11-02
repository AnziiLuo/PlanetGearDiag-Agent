"""阶段四：缺失证据分析器(EvidenceGapAnalyzer)。

目标:针对每个 top-k 假设,识别还缺哪些类别的证据,并给出建议 skill。
返回结果会被 ``next_question_generator`` 进一步包装成 NextDiagnosticQuestion。
"""
from __future__ import annotations

from typing import Any

from schemas.evidence_schema import EvidenceObject
from schemas.hypothesis_schema import HypothesisState

# 假设缺失证据 → 建议 skill 列表的映射表(可逐步扩充)
GAP_TO_SKILLS: dict[str, list[str]] = {
    "order-domain verification": ["tach_preprocessor", "angular_resampler", "order_envelope_spectrum"],
    "planet-related order/frequency match": ["order_envelope_spectrum", "planetary_tsa"],
    "multi-segment repeatability": ["repeat_analysis_on_other_segments"],
    "GMF-related evidence": ["gmf_sideband_detector", "peak_to_theory_matcher"],
    "TSA or order-domain support": ["time_synchronous_average", "order_envelope_spectrum"],
    "ring-related modulation": ["gmf_sideband_detector", "order_envelope_spectrum"],
    "bearing geometry/frequency reference": ["bearing_frequency_calculator"],
    "envelope/order envelope match": ["envelope_spectrum", "order_envelope_spectrum"],
    "carrier-frequency matching": ["peak_to_theory_matcher"],
    "absence_of_local_fault_evidence": ["spectral_kurtosis", "envelope_spectrum"],
    "order-envelope repetition": ["order_envelope_spectrum"],
    "planet-synchronous TSA evidence": ["planetary_tsa"],
    "tach quality contradiction": ["tachometer_quality_check"],
    "order/time-domain inconsistency": ["welch_psd", "order_envelope_spectrum"],
    "geometry inconsistency": ["gear_config_validator"],
    "reference reliability warnings": ["theoretical_reference_validator"],
    "non-theoretical broad-band impulsive evidence": ["spectral_kurtosis", "envelope_spectrum"],
    "channel_inconsistency": ["channel_consistency_check"],
    "abnormal_broadband_impulse": ["spectral_kurtosis"],
    "lack_of_repeatability": ["repeat_analysis_on_other_segments"],
    "strong_resonance_band": ["spectral_kurtosis", "fast_kurtogram"],
    "no_fault_frequency_match": ["peak_to_theory_matcher"],
    "broadband_impulsive_or_friction_evidence": ["spectral_kurtosis", "envelope_spectrum"],
}


def analyze_gaps_for_hypothesis(hypothesis: HypothesisState) -> list[dict[str, Any]]:
    """针对单个 hypothesis 识别缺失证据,并附上建议 skill 列表。"""
    gaps: list[dict[str, Any]] = []
    for missing in hypothesis.missing_evidence:
        suggested_skills = GAP_TO_SKILLS.get(missing, [])
        importance = "high" if missing.lower().startswith(("order", "planet", "gmf")) else "medium"
        gaps.append(
            {
                "evidence_name": missing,
                "importance": importance,
                "reason": f"假设 {hypothesis.name} 当前缺少 {missing}",
                "suggested_skills": suggested_skills,
            }
        )
    return gaps


def analyze_gaps(
    hypotheses: list[HypothesisState],
    evidences: list[EvidenceObject] | None = None,
    top_k: int = 5,
) -> dict[str, list[dict[str, Any]]]:
    """对 top-k 假设逐一分析缺失证据。"""
    _ = evidences  # 保留参数以匹配规划文档输入,后续可基于 evidence 列表细化判断
    ranked = sorted(hypotheses, key=lambda item: item.current_score, reverse=True)[:top_k]
    return {hyp.name: analyze_gaps_for_hypothesis(hyp) for hyp in ranked}
