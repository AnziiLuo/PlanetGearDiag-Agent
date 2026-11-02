from __future__ import annotations

from typing import Any

from schemas.report_claim_schema import ReportClaim


EVIDENCE_REQUIRED_TYPES = (
    "evidence_claim",
    "hypothesis_claim",
    "confidence_claim",
    "final_conclusion_claim",
)


class EvidenceLinker:
    """Ensure each claim has the right evidence/tool_call linkage to be auditable."""

    def link_claim(self, claim: ReportClaim, context: dict[str, Any]) -> ReportClaim:
        if claim.claim_type not in EVIDENCE_REQUIRED_TYPES:
            return claim
        if claim.linked_evidence_ids:
            self._populate_tool_calls(claim, context)
            return claim
        inferred = self._infer_evidence_links(claim, context)
        if inferred:
            claim.linked_evidence_ids = inferred
        self._populate_tool_calls(claim, context)
        return claim

    def link_claims(self, claims: list[ReportClaim], context: dict[str, Any]) -> list[ReportClaim]:
        return [self.link_claim(c, context) for c in claims]

    @staticmethod
    def _infer_evidence_links(claim: ReportClaim, context: dict[str, Any]) -> list[str]:
        if not claim.related_hypothesis_ids:
            return []
        result: set[str] = set()
        for hyp in context.get("top_hypotheses") or []:
            if not hyp:
                continue
            if hyp.get("hypothesis_id") in claim.related_hypothesis_ids:
                for eid in hyp.get("supporting_evidence_ids", []) or []:
                    result.add(eid)
                for eid in hyp.get("contradicting_evidence_ids", []) or []:
                    result.add(eid)
        return sorted(result)

    @staticmethod
    def _populate_tool_calls(claim: ReportClaim, context: dict[str, Any]) -> None:
        if claim.linked_tool_call_ids:
            return
        if not claim.linked_evidence_ids:
            return
        evidence_to_tool: dict[str, str] = {}
        for ev in context.get("evidence") or []:
            if not ev:
                continue
            tool_call_id = (ev.get("observed") or {}).get("tool_call_id") if isinstance(ev.get("observed"), dict) else None
            if tool_call_id:
                evidence_to_tool[ev.get("evidence_id")] = tool_call_id
        tool_ids: list[str] = []
        for eid in claim.linked_evidence_ids:
            tc = evidence_to_tool.get(eid)
            if tc and tc not in tool_ids:
                tool_ids.append(tc)
        claim.linked_tool_call_ids = tool_ids
