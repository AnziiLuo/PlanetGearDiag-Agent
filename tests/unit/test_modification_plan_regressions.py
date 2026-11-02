"""一致性/修改方案回归 (C fix / D2 / I5 等)。

adjudication_basis: mechanism_only
(K1b 协议: 断言为机制级行为验证, 不编码数据集"谁对"裁定; 详见
 tests/unit/test_adjudication_basis_protocol.py。)
"""
from __future__ import annotations

from agents.agentic_controller import AgenticController
from reasoning.contradiction_detector import detect_contradictions
from reasoning.hypothesis_score_calculator import clamp_llm_delta, support_rules_for_evidence
from reasoning.severity_calibrator import calibrate_fault_severity
from schemas.evidence_schema import EvidenceObject
from schemas.hypothesis_schema import HypothesisState
from skills.frequency_domain._spectral_defaults import resolve_direct_welch_nperseg


def _hypothesis(*, score: float = 0.45, supporting_ids: list[str] | None = None) -> HypothesisState:
    return HypothesisState(
        hypothesis_id="HYP1",
        session_id="DS1",
        name="planet_gear_local_fault",
        description="planet local fault",
        prior=0.1,
        current_score=score,
        confidence_level="medium",
        supporting_evidence_ids=supporting_ids or ["EV_ENV"],
    )


def _evidence(evidence_type: str, observed: dict[str, object] | None = None) -> EvidenceObject:
    return EvidenceObject(
        evidence_id="EV_ENV" if "envelope" in evidence_type else f"EV_{evidence_type}",
        session_id="DS1",
        evidence_type=evidence_type,
        method="test",
        confidence_hint=0.8,
        observed=observed or {},
    )


def test_llm_delta_skips_inactive_and_decays_stale_snapshot() -> None:
    adjustments = [
        {"delta": 0.3, "active": True, "evidence_snapshot": ["EV_OLD"]},
        {"delta": 0.2, "active": False, "evidence_snapshot": ["EV_NEW"]},
        {"delta": -0.1, "reverted_at": "2026-06-14T00:00:00Z"},
    ]
    assert clamp_llm_delta(adjustments, current_evidence_snapshot=["EV_NEW"]) == 0.15


def test_spectral_kurtosis_does_not_support_structural_resonance() -> None:
    hypotheses = {rule.hypothesis_name for rule in support_rules_for_evidence("spectral_kurtosis_band")}
    assert "structural_resonance" not in hypotheses


def test_new_trend_evidence_supports_distributed_wear_conservatively() -> None:
    feature_trend = {
        rule.hypothesis_name: rule.weight
        for rule in support_rules_for_evidence("feature_trend")
    }
    baseline = {
        rule.hypothesis_name: rule.weight
        for rule in support_rules_for_evidence("baseline_deviation")
    }
    assert feature_trend["distributed_gear_wear"] == 0.65
    assert baseline["shaft_or_mechanical_modulation"] == 0.30
    assert "sun_gear_local_fault" not in feature_trend


def test_envelope_no_theory_match_requires_usable_reference() -> None:
    ev = _evidence(
        "envelope_periodic_impulse",
        observed={"top_peaks": [{"frequency_hz": 123.0}], "matched_reference_count": 0},
    )

    without_reference = detect_contradictions(
        "DS1",
        _hypothesis(),
        [ev],
        quality_state={},
        theoretical_reference_summary={},
    )
    assert "envelope_lacks_theoretical_match" not in {c.rule_name for c in without_reference}

    with_reference = detect_contradictions(
        "DS1",
        _hypothesis(),
        [ev],
        quality_state={},
        theoretical_reference_summary={"reliability": "high", "mesh_frequency_hz": 320.0},
    )
    assert "envelope_lacks_theoretical_match" in {c.rule_name for c in with_reference}


def test_single_envelope_domain_does_not_trigger_missing_mesh_family_support() -> None:
    ev = _evidence("envelope_periodic_impulse", observed={"band_source": "spectral_kurtosis"})
    contradictions = detect_contradictions(
        "DS1",
        _hypothesis(score=0.45),
        [ev],
        quality_state={},
        theoretical_reference_summary={},
    )
    assert "missing_mesh_family_support" not in {c.rule_name for c in contradictions}


def test_severity_calibrator_uses_trend_baseline_and_condition_indicator() -> None:
    result = calibrate_fault_severity(
        [
            _evidence("feature_trend", {"alarm_trend": "rising"}),
            _evidence("baseline_deviation", {"baseline_deviation_score": 3.2}),
            _evidence("gear_condition_indicator", {"condition_index": 6.5}),
        ],
        top_hypothesis="distributed_gear_wear",
    )
    assert result["severity"] == "severe"
    assert result["score"] >= 0.65


def test_severity_calibrator_marks_context_hypothesis_not_applicable() -> None:
    # E5 GT-revision (2026-07-08): carrier_modulation_only 移出 not_applicable ——
    # 强 carrier 调制常与载荷不均/几何偏差并存 (GT 案例边带能量 11.5×GMF), 应有严重度;
    # 无证据时落 "unknown"。纯上下文类假设 (load_fluctuation 等) 语义不变。
    result = calibrate_fault_severity([], top_hypothesis="carrier_modulation_only")
    assert result["severity"] == "unknown"
    result2 = calibrate_fault_severity([], top_hypothesis="load_fluctuation")
    assert result2["severity"] == "not_applicable"


def test_envelope_multi_band_variants_include_user_sk_and_gmf() -> None:
    controller = AgenticController.__new__(AgenticController)

    class _Signal:
        sampling_rate_hz = 12000.0

    variants = controller._build_envelope_band_variants(
        base_params={
            "low_hz": 650.0,
            "high_hz": 900.0,
            "band_source": "user",
            "band_confidence": 0.5,
        },
        blackboard_summary={
            "latest_recommended_bands": {
                "spectral_kurtosis": {"low_hz": 3500.0, "high_hz": 4100.0, "confidence": 0.72}
            },
            "theoretical_reference_summary": {"mesh_frequency_hz": 1600.0},
        },
        signal=_Signal(),
    )
    labels = [item["label"] for item in variants]
    assert labels == [
        "user_requested_band",
        "spectral_kurtosis_resonance_band",
        "theoretical_gmf_mesh_band",
    ]


def test_direct_welch_nperseg_uses_stable_default_and_records_source() -> None:
    nperseg, source = resolve_direct_welch_nperseg({}, sample_count=65536)
    assert nperseg == 1024
    assert source == "spectral_parameter_builder.default"

    nperseg_user, source_user = resolve_direct_welch_nperseg({"nperseg": 4096}, sample_count=65536)
    assert nperseg_user == 4096
    assert source_user == "user"
