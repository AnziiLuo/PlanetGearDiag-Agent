from __future__ import annotations

from report.report_claim_builder import ReportClaimBuilder


def _ctx() -> dict:
    return {
        "asset": {"asset_name": "rig", "gearbox_type": "single_stage_planetary"},
        "session": {"session_id": "DS_1", "user_goal": "diagnose"},
        "quality_reports": [
            {"signal_id": "SIG_1", "overall_quality": "good", "evidence_ids": ["EV_q1"]}
        ],
        "theoretical_reference": {"reliability": "high"},
        "top_hypotheses": [
            {
                "hypothesis_id": "HYP_planet",
                "name": "行星轮局部故障",
                "current_score": 0.46,
                "confidence_level": "low_to_medium",
                "supporting_evidence_ids": ["EV_a", "EV_b"],
                "contradicting_evidence_ids": ["EV_c"],
                "missing_evidence": ["阶次域验证"],
                "alternative_explanations": ["啮合调制"],
            }
        ],
        "key_evidence": [
            {
                "evidence_id": "EV_a",
                "evidence_type": "envelope_peak",
                "method": "envelope_spectrum",
            }
        ],
        "contradictions": [
            {
                "rule_name": "missing_order_validation",
                "evidence_id": "EV_c",
                "hypothesis_id": "HYP_planet",
                "message": "缺少阶次域复核",
                "severity": "medium",
            }
        ],
        "rag_claims": [
            {
                "rag_claim_id": "RAGC_1",
                "claim_type": "method_limitation",
                "claim_text": "FFT 在变速下不可靠。",
            }
        ],
        "citations": [
            {"citation_id": "CIT_1", "rag_claim_id": "RAGC_1"}
        ],
        "evidence": [
            {
                "evidence_id": "EV_a",
                "method": "envelope_spectrum",
                "observed": {"tool_call_id": "TC_a"},
            }
        ],
    }


def test_hypothesis_claims_include_evidence_links():
    claims = ReportClaimBuilder().build_for_section(
        report_id="REPORT_1",
        section_id="RSEC_1",
        section_type="hypothesis_assessment",
        context=_ctx(),
    )
    assert claims
    c = claims[0]
    assert c.claim_type == "hypothesis_claim"
    assert c.linked_evidence_ids == ["EV_a", "EV_b"]
    assert c.support_score == 0.46
    assert c.confidence_level == "low_to_medium"


def test_critique_claims_link_alternatives_and_contradictions():
    claims = ReportClaimBuilder().build_for_section(
        report_id="REPORT_1",
        section_id="RSEC_2",
        section_type="critique_and_alternatives",
        context=_ctx(),
    )
    text = "\n".join(c.claim_text for c in claims)
    assert "缺少阶次域复核" in text
    assert "替代解释" in text
    assert any(c.claim_strength == "refutation" for c in claims)


def test_knowledge_claims_link_citations():
    claims = ReportClaimBuilder().build_for_section(
        report_id="REPORT_1",
        section_id="RSEC_3",
        section_type="knowledge_grounding",
        context=_ctx(),
    )
    assert claims
    assert "RAGC_1" in claims[0].linked_rag_claim_ids
    assert "CIT_1" in claims[0].linked_citation_ids


def test_recommendations_have_levels():
    claims = ReportClaimBuilder().build_for_section(
        report_id="REPORT_1",
        section_id="RSEC_4",
        section_type="recommendations",
        context={**_ctx(), "top_hypotheses": [{**_ctx()["top_hypotheses"][0], "confidence_level": "medium"}]},
    )
    levels = {c.recommendation_level for c in claims}
    assert "level1_analysis" in levels
    assert "level2_inspection" in levels


def test_conclusion_links_top_hypothesis():
    claims = ReportClaimBuilder().build_for_section(
        report_id="REPORT_1",
        section_id="RSEC_5",
        section_type="conclusion",
        context=_ctx(),
    )
    assert claims
    c = claims[0]
    assert c.claim_type == "final_conclusion_claim"
    assert "HYP_planet" in c.related_hypothesis_ids
