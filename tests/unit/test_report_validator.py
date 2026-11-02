from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_report_claim_id, new_report_id, new_report_section_id
from report.report_validator import ReportValidator
from schemas.report_claim_schema import ReportClaim
from schemas.report_schema import ReportRecord
from schemas.report_section_schema import ReportSection


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _claim(claim_type: str, **kwargs) -> ReportClaim:
    return ReportClaim(
        claim_id=new_report_claim_id(),
        report_id="REPORT_1",
        section_id="RSEC_1",
        claim_type=claim_type,  # type: ignore[arg-type]
        claim_text=kwargs.pop("claim_text", "x"),
        created_at=_now(),
        **kwargs,
    )


def _report() -> ReportRecord:
    return ReportRecord(
        report_id=new_report_id(),
        session_id="DS_1",
        agent_run_id=None,
        report_type="default_diagnosis_report",
        template_name="default_diagnosis_report",
        title="t",
        status="draft",
        language="zh",
        version=1,
        created_at=_now(),
    )


def _section(section_type: str, idx: int) -> ReportSection:
    return ReportSection(
        section_id=new_report_section_id(),
        report_id="REPORT_1",
        section_type=section_type,  # type: ignore[arg-type]
        title=section_type,
        order_index=idx,
        created_at=_now(),
    )


def test_validator_flags_missing_evidence():
    validator = ReportValidator()
    claims = [_claim("hypothesis_claim", related_hypothesis_ids=["HYP_p"])]
    result = validator.validate(_report(), [_section("limitations", 0), _section("critique_and_alternatives", 1)], claims, context={})
    rules = {i.rule_name for i in result.issues}
    assert "claim_requires_evidence" in rules
    assert result.status == "failed"


def test_validator_flags_asset_nominal_speed_leak_when_signal_speed_used():
    validator = ReportValidator()
    section = _section("asset_and_context", 0)
    section.content_markdown = "齿轮构型参数：\n- nominal_speed: None"
    context = {
        "speed_reference": {
            "source": "signal",
            "source_path": "signals.metadata_json.nominal_speed",
            "nominal_speed": {"member": "sun", "value": 600.0, "unit": "rpm"},
        }
    }
    result = validator.validate(
        _report(),
        [section, _section("limitations", 1), _section("critique_and_alternatives", 2)],
        [],
        context=context,
    )
    rules = {i.rule_name for i in result.issues}
    assert "asset_nominal_speed_leak" in rules


def test_validator_flags_missing_citation():
    validator = ReportValidator()
    claim = _claim("knowledge_claim", claim_text="文献支持 X")
    result = validator.validate(_report(), [_section("limitations", 0), _section("critique_and_alternatives", 1)], [claim], context={})
    rules = {i.rule_name for i in result.issues}
    assert "knowledge_claim_requires_citation" in rules


def test_validator_flags_high_confidence_without_multi_evidence():
    validator = ReportValidator()
    claim = _claim(
        "final_conclusion_claim",
        confidence_level="high",
        linked_evidence_ids=["EV_a"],
        related_hypothesis_ids=["HYP_p"],
        claim_text="支持度高",
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    result = validator.validate(_report(), sections, [claim], context={})
    rules = {i.rule_name for i in result.issues}
    assert "high_confidence_requires_multiple_evidence" in rules


def test_validator_flags_missing_limitations():
    validator = ReportValidator()
    sections = [_section("executive_summary", 0)]
    result = validator.validate(_report(), sections, [], context={})
    rules = {i.rule_name for i in result.issues}
    assert "report_must_include_limitations" in rules


def test_validator_flags_high_risk_recommendation_without_review():
    validator = ReportValidator()
    claim = _claim(
        "recommendation_claim",
        claim_text="建议立即停机",
        recommendation_level="level3_maintenance",
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    result = validator.validate(_report(), sections, [claim], context={}, human_review_approved=False)
    rules = {i.rule_name for i in result.issues}
    assert "recommendation_requires_confidence_and_review" in rules


def test_validator_passes_high_risk_recommendation_with_review():
    validator = ReportValidator()
    claim = _claim(
        "recommendation_claim",
        claim_text="建议立即停机",
        recommendation_level="level3_maintenance",
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    result = validator.validate(_report(), sections, [claim], context={}, human_review_approved=True)
    rules = {i.rule_name for i in result.issues}
    assert "recommendation_requires_confidence_and_review" not in rules


def test_validator_flags_overconfident_language():
    validator = ReportValidator()
    claim = _claim(
        "final_conclusion_claim",
        claim_text="已确诊为行星轮故障",
        confidence_level="medium",
        linked_evidence_ids=["EV_a", "EV_b", "EV_c"],
        related_hypothesis_ids=["HYP_p"],
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    result = validator.validate(_report(), sections, [claim], context={})
    rules = {i.rule_name for i in result.issues}
    assert "forbidden_phrase" in rules or "overconfident_language" in rules


def test_validator_flags_gmf_only_localization():
    validator = ReportValidator()
    claim = _claim(
        "final_conclusion_claim",
        claim_text="支持局部故障",
        confidence_level="medium",
        linked_evidence_ids=["EV_g"],
        related_hypothesis_ids=["HYP_p"],
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    context = {
        "evidence": [
            {"evidence_id": "EV_g", "method": "GMF_sideband"}
        ]
    }
    result = validator.validate(_report(), sections, [claim], context=context)
    rules = {i.rule_name for i in result.issues}
    assert "gmf_sideband_cannot_localize_alone" in rules


def test_validator_passes_clean_report():
    validator = ReportValidator()
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    result = validator.validate(_report(), sections, [], context={})
    assert result.status in ("passed", "passed_with_warnings")


# --- PR 1.2 regression tests --------------------------------------------------


def test_envelope_band_source_recognised_via_selected_band_list():
    """Envelope skill writes ``observed.selected_band = [low_hz, high_hz]``;
    the validator must accept that as a documented band source instead of
    flipping an ``envelope_requires_band_source`` issue."""
    validator = ReportValidator()
    claim = _claim(
        "evidence_claim",
        claim_text="包络谱观察到周期冲击",
        linked_evidence_ids=["EV_env"],
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    context = {
        "evidence": [
            {
                "evidence_id": "EV_env",
                "method": "envelope_spectrum",
                "observed": {"selected_band": [1500.0, 5000.0], "top_peaks": []},
            }
        ]
    }
    result = validator.validate(_report(), sections, [claim], context=context)
    rules = {i.rule_name for i in result.issues}
    assert "envelope_requires_band_source" not in rules


def test_envelope_band_source_recognised_via_low_hz_high_hz_parameters():
    """Same rule must also accept ``observed.parameters.{low_hz,high_hz}``."""
    validator = ReportValidator()
    claim = _claim(
        "evidence_claim",
        claim_text="包络谱观察到周期冲击",
        linked_evidence_ids=["EV_env"],
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    context = {
        "evidence": [
            {
                "evidence_id": "EV_env",
                "method": "envelope_spectrum",
                "observed": {"parameters": {"low_hz": 1500.0, "high_hz": 5000.0}},
            }
        ]
    }
    result = validator.validate(_report(), sections, [claim], context=context)
    rules = {i.rule_name for i in result.issues}
    assert "envelope_requires_band_source" not in rules


def test_envelope_without_band_source_still_flagged():
    validator = ReportValidator()
    claim = _claim(
        "evidence_claim",
        claim_text="包络谱观察到周期冲击",
        linked_evidence_ids=["EV_env"],
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    context = {
        "evidence": [
            {
                "evidence_id": "EV_env",
                "method": "envelope_spectrum",
                "observed": {"top_peaks": []},
            }
        ]
    }
    result = validator.validate(_report(), sections, [claim], context=context)
    rules = {i.rule_name for i in result.issues}
    assert "envelope_requires_band_source" in rules


def test_variable_speed_warning_triggers_for_welch_psd_method():
    """Stationary-spectrum methods like ``Welch_PSD`` must trigger the
    variable-speed warning when no limitation is documented."""
    validator = ReportValidator()
    claim = _claim(
        "evidence_claim",
        claim_text="谱中观察到啮合频率",
        linked_evidence_ids=["EV_psd"],
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    context = {
        "quality_reports": [{"speed_variation": {"variable": True}}],
        "evidence": [
            {
                "evidence_id": "EV_psd",
                "method": "Welch_PSD + sideband detection",
                "limitations": [],
            }
        ],
    }
    result = validator.validate(_report(), sections, [claim], context=context)
    rules = {i.rule_name for i in result.issues}
    assert "variable_speed_fft_warning_required" in rules


def test_variable_speed_warning_skipped_for_order_envelope_methods():
    """Order-tracked / envelope methods are inherently variable-speed-safe
    and must NOT trigger the warning."""
    validator = ReportValidator()
    claim = _claim(
        "evidence_claim",
        claim_text="阶次包络谱中观察到峰",
        linked_evidence_ids=["EV_env_order"],
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    context = {
        "quality_reports": [{"speed_variation": {"variable": True}}],
        "evidence": [
            {
                "evidence_id": "EV_env_order",
                "method": "order_envelope_spectrum",
                "limitations": [],
            }
        ],
    }
    result = validator.validate(_report(), sections, [claim], context=context)
    rules = {i.rule_name for i in result.issues}
    assert "variable_speed_fft_warning_required" not in rules


def test_recommendation_high_risk_keyword_overrides_preset_level1():
    """A user-edited claim_text containing high-risk keywords (e.g. 立即停机)
    must escalate to level3_maintenance even if the preset
    recommendation_level is level1_analysis. This guards the
    PATCH /api/report-claims/{id} edit path."""
    from report.recommendation_guard import RecommendationGuard

    guard = RecommendationGuard()
    claim = _claim(
        "recommendation_claim",
        claim_text="建议立即停机更换轴承",
        recommendation_level="level1_analysis",
    )
    assert guard.classify(claim) == "level3_maintenance"
    assert guard.is_high_risk(claim) is True


def test_recommendation_preset_level_kept_when_no_high_risk_keyword():
    from report.recommendation_guard import RecommendationGuard

    guard = RecommendationGuard()
    claim = _claim(
        "recommendation_claim",
        claim_text="建议复测一次",
        recommendation_level="level1_analysis",
    )
    assert guard.classify(claim) == "level1_analysis"


def test_validator_recommendation_gate_triggered_by_edited_claim_text():
    validator = ReportValidator()
    claim = _claim(
        "recommendation_claim",
        claim_text="建议立即停机并更换行星轴承",
        recommendation_level="level1_analysis",
    )
    sections = [_section("limitations", 0), _section("critique_and_alternatives", 1)]
    result = validator.validate(_report(), sections, [claim], context={}, human_review_approved=False)
    rules = {i.rule_name for i in result.issues}
    assert "recommendation_requires_confidence_and_review" in rules
