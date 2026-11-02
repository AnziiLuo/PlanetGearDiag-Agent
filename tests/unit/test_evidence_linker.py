from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_report_claim_id
from report.evidence_linker import EvidenceLinker
from schemas.report_claim_schema import ReportClaim


def _make_claim(claim_type: str, **kwargs) -> ReportClaim:
    return ReportClaim(
        claim_id=new_report_claim_id(),
        report_id="REPORT_1",
        section_id="RSEC_1",
        claim_type=claim_type,  # type: ignore[arg-type]
        claim_text="x",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        **kwargs,
    )


def test_evidence_linker_skips_non_evidence_claims():
    linker = EvidenceLinker()
    claim = _make_claim("data_quality_claim")
    result = linker.link_claim(claim, {"top_hypotheses": []})
    assert result.linked_evidence_ids == []


def test_evidence_linker_infers_links_from_hypothesis():
    linker = EvidenceLinker()
    claim = _make_claim(
        "hypothesis_claim",
        related_hypothesis_ids=["HYP_planet"],
    )
    ctx = {
        "top_hypotheses": [
            {
                "hypothesis_id": "HYP_planet",
                "supporting_evidence_ids": ["EV_a", "EV_b"],
                "contradicting_evidence_ids": ["EV_c"],
            }
        ],
        "evidence": [],
    }
    result = linker.link_claim(claim, ctx)
    assert set(result.linked_evidence_ids) == {"EV_a", "EV_b", "EV_c"}


def test_evidence_linker_populates_tool_calls():
    linker = EvidenceLinker()
    claim = _make_claim(
        "hypothesis_claim",
        linked_evidence_ids=["EV_a"],
    )
    ctx = {
        "top_hypotheses": [],
        "evidence": [
            {
                "evidence_id": "EV_a",
                "observed": {"tool_call_id": "TC_a"},
            }
        ],
    }
    result = linker.link_claim(claim, ctx)
    assert result.linked_tool_call_ids == ["TC_a"]
