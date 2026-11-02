"""多频带包络谱交叉验证 — 报告渲染 + validator 单元测试 (修订方案 §5 / §6)。"""
from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_report_claim_id, new_report_id, new_report_section_id
from report.report_section_builder import ReportSectionBuilder
from report.report_validator import ReportValidator
from schemas.report_claim_schema import ReportClaim
from schemas.report_schema import ReportRecord
from schemas.report_section_schema import ReportSection


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _section(section_type: str, idx: int = 0) -> ReportSection:
    return ReportSection(
        section_id=new_report_section_id(),
        report_id="REPORT_1",
        section_type=section_type,  # type: ignore[arg-type]
        title=section_type,
        order_index=idx,
        created_at=_now(),
    )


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


def _aggregate_ev(stable, unmatched=None, total=2):
    return {
        "evidence_id": "EV_agg",
        "evidence_type": "envelope_multiband_consistency",
        "method": "envelope_spectrum_multiband",
        "observed": {
            "total_band_count": total,
            "stable_matched_references": stable,
            "dominant_unmatched_peaks": unmatched or [],
            "limitations": ["Stable low-frequency modulation does not uniquely localize sun/planet/ring."],
        },
    }


def _envelope_ev(eid="EV_env"):
    return {
        "evidence_id": eid,
        "evidence_type": "envelope_periodic_impulse",
        "method": "envelope_spectrum",
        "observed": {"selected_band": [193.0, 321.0], "band_source": "theoretical_reference"},
    }


# --- §5 报告渲染 -----------------------------------------------------------------

def test_section_renders_cross_band_stable_reference():
    builder = ReportSectionBuilder()
    stable = [{
        "reference": "planet_local_fault", "reference_hz": 7.15,
        "band_count": 2, "total_band_count": 2,
        "observed_peaks_hz": [7.3, 7.58], "max_relative_error": 0.06,
        "sources": ["theoretical_reference", "spectral_kurtosis"],
        "min_sk_best_score": 2.14, "is_top3_in_any_band": True,
    }]
    context = {"key_evidence": [], "evidence": [_aggregate_ev(stable), _envelope_ev()]}
    md = builder.build_key_evidence(_section("key_evidence"), context, [])
    assert "多频带交叉验证" in md
    assert "planet_local_fault" in md
    assert "2/2" in md
    assert "弱冲击" in md          # min_sk_best_score<3 → 标注仅支持存在性
    assert "不足以排他定位" in md


def test_section_renders_single_band_candidate_when_no_aggregate():
    builder = ReportSectionBuilder()
    context = {"key_evidence": [], "evidence": [_envelope_ev()]}
    md = builder.build_key_evidence(_section("key_evidence"), context, [])
    assert "单一解调带" in md
    assert "候选" in md


def test_section_renders_unmatched_stable_peak():
    builder = ReportSectionBuilder()
    stable = [{
        "reference": "planet_local_fault", "reference_hz": 7.15, "band_count": 2,
        "total_band_count": 2, "observed_peaks_hz": [7.3, 7.58],
        "max_relative_error": 0.06, "sources": ["theoretical_reference"],
        "min_sk_best_score": None, "is_top3_in_any_band": True,
    }]
    unmatched = [{"frequency_hz": 10.02, "band_count": 2, "max_amplitude": 0.18,
                  "sources": ["theoretical_reference", "spectral_kurtosis"]}]
    context = {"key_evidence": [], "evidence": [_aggregate_ev(stable, unmatched)]}
    md = builder.build_key_evidence(_section("key_evidence"), context, [])
    assert "10.02" in md
    assert "替代解释" in md


# --- §6 validator -----------------------------------------------------------------

def _validate(context, claims):
    validator = ReportValidator()
    return validator.validate(
        _report(),
        [_section("limitations", 0), _section("critique_and_alternatives", 1)],
        claims,
        context=context,
    )


def test_validator_flags_single_band_overclaim_medium():
    env = _envelope_ev()
    claim = _claim("final_conclusion_claim", linked_evidence_ids=[env["evidence_id"]],
                   related_hypothesis_ids=["HYP_planet"])
    result = _validate({"evidence": [env]}, [claim])
    issue = next((i for i in result.issues if i.rule_name == "envelope_single_band_overclaim"), None)
    assert issue is not None
    assert issue.severity == "medium"
    assert result.status != "failed"      # 中等风险, 不判失败


def test_validator_no_overclaim_when_aggregate_present():
    env = _envelope_ev()
    agg = _aggregate_ev([{
        "reference": "planet_local_fault", "reference_hz": 7.15, "band_count": 2,
        "total_band_count": 2, "observed_peaks_hz": [7.3], "max_relative_error": 0.02,
        "sources": ["theoretical_reference"], "min_sk_best_score": None, "is_top3_in_any_band": True,
    }])
    claim = _claim("final_conclusion_claim", linked_evidence_ids=[env["evidence_id"]],
                   related_hypothesis_ids=["HYP_planet"])
    result = _validate({"evidence": [env, agg]}, [claim])
    rules = {i.rule_name for i in result.issues}
    assert "envelope_single_band_overclaim" not in rules
