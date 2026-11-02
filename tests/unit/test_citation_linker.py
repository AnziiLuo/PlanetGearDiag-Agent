from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_report_claim_id
from report.citation_linker import CitationLinker
from schemas.report_claim_schema import ReportClaim


def _make_claim(claim_type: str, **kwargs) -> ReportClaim:
    text = kwargs.pop("claim_text", "x")
    return ReportClaim(
        claim_id=new_report_claim_id(),
        report_id="REPORT_1",
        section_id="RSEC_1",
        claim_type=claim_type,  # type: ignore[arg-type]
        claim_text=text,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        **kwargs,
    )


def test_citation_linker_skips_non_citation_claims():
    linker = CitationLinker()
    claim = _make_claim("data_quality_claim")
    out = linker.link_claim(claim, {"rag_claims": [], "citations": []})
    assert out.linked_citation_ids == []


def test_citation_linker_picks_up_citations_via_rag():
    linker = CitationLinker()
    claim = _make_claim(
        "knowledge_claim",
        linked_rag_claim_ids=["RAGC_1"],
    )
    ctx = {
        "rag_claims": [{"rag_claim_id": "RAGC_1", "claim_text": "..."}],
        "citations": [{"citation_id": "CIT_a", "rag_claim_id": "RAGC_1"}],
    }
    out = linker.link_claim(claim, ctx)
    assert "CIT_a" in out.linked_citation_ids


class _DummyRagAgent:
    def ground_claim(self, **kwargs):
        return {
            "rag_claim_ids": ["RAGC_new"],
            "citation_ids": ["CIT_new"],
        }


def test_citation_linker_falls_back_to_rag_agent():
    linker = CitationLinker(rag_agent=_DummyRagAgent())
    claim = _make_claim("knowledge_claim", claim_text="some claim")
    ctx = {"session": {"session_id": "DS_1"}, "rag_claims": [], "citations": []}
    out = linker.link_claim(claim, ctx)
    assert "CIT_new" in out.linked_citation_ids
    assert "RAGC_new" in out.linked_rag_claim_ids
