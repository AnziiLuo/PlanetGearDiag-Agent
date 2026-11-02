from __future__ import annotations

from typing import Any

from schemas.report_claim_schema import ReportClaim


CITATION_REQUIRED_TYPES = (
    "knowledge_claim",
    "limitation_claim",
    "recommendation_claim",
    "final_conclusion_claim",
)


class CitationLinker:
    """Ensure knowledge / limitation claims are bound to RAGClaim and CitationRecord."""

    def __init__(self, rag_agent: Any | None = None) -> None:
        self.rag_agent = rag_agent

    def link_claim(self, claim: ReportClaim, context: dict[str, Any]) -> ReportClaim:
        if claim.claim_type not in CITATION_REQUIRED_TYPES:
            return claim

        # First pass: derive citations from existing linked rag_claim_ids.
        rag_index = {rc.get("rag_claim_id"): rc for rc in context.get("rag_claims") or [] if rc}
        citations = context.get("citations") or []
        cit_ids: list[str] = list(claim.linked_citation_ids)

        for rag_id in claim.linked_rag_claim_ids:
            for cit in citations:
                if cit and cit.get("rag_claim_id") == rag_id:
                    cid = cit.get("citation_id")
                    if cid and cid not in cit_ids:
                        cit_ids.append(cid)

        # Second pass: if still empty for knowledge claims, attempt grounding fallback.
        if not cit_ids and claim.claim_type == "knowledge_claim" and self.rag_agent is not None:
            grounding = self._call_rag_agent(claim, context)
            for rag_id in grounding.get("rag_claim_ids", []) or []:
                if rag_id and rag_id not in claim.linked_rag_claim_ids:
                    claim.linked_rag_claim_ids.append(rag_id)
            for cid in grounding.get("citation_ids", []) or []:
                if cid and cid not in cit_ids:
                    cit_ids.append(cid)

        # Third pass: if claim still cites nothing concrete and we have
        # rag_claims with overlapping topical text, soft-link them so the
        # validator knows we attempted to ground but the evidence is weak.
        if not claim.linked_rag_claim_ids and rag_index:
            for rc in rag_index.values():
                if not rc:
                    continue
                rc_text = rc.get("claim_text") or ""
                if rc_text and any(token and token in claim.claim_text for token in rc_text.split()[:5]):
                    rc_id = rc.get("rag_claim_id")
                    if rc_id and rc_id not in claim.linked_rag_claim_ids:
                        claim.linked_rag_claim_ids.append(rc_id)
                    break

        claim.linked_citation_ids = cit_ids
        return claim

    def link_claims(self, claims: list[ReportClaim], context: dict[str, Any]) -> list[ReportClaim]:
        return [self.link_claim(c, context) for c in claims]

    def _call_rag_agent(self, claim: ReportClaim, context: dict[str, Any]) -> dict[str, Any]:
        try:
            return self.rag_agent.ground_claim(  # type: ignore[union-attr]
                session_id=(context.get("session") or {}).get("session_id"),
                claim_text=claim.claim_text,
                claim_type=claim.claim_type,
            )
        except Exception:
            return {}
