from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_knowledge_card_id
from schemas.chunk_schema import DocumentChunk
from schemas.document_schema import DocumentRecord
from schemas.knowledge_card_schema import PaperCard


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _confidence_for(level: str) -> float:
    table = {
        "industrial_case": 0.80,
        "lab_seeded_fault": 0.70,
        "review": 0.65,
        "manual": 0.75,
        "simulation": 0.45,
        "unknown": 0.40,
    }
    return table.get(level, 0.40)


class PaperCardBuilder:
    """Builds a single PaperCard per parsed paper.

    Most fields are taken straight from the validated DocumentMetadata. Free
    text findings are not extracted by rules — that is the LLM-driven
    KnowledgeExtractionAgent's job in a follow-up step.
    """

    CARD_TYPES = {"paper", "review", "method_note"}

    def build(self, document: DocumentRecord, chunks: list[DocumentChunk]) -> list[PaperCard]:
        if document.document_type not in self.CARD_TYPES:
            return []
        meta = document.metadata
        title = meta.title or document.filename
        evidence_level = meta.evidence_level or "unknown"
        validated_on = self._map_validation(evidence_level)
        confidence = _confidence_for(evidence_level)
        relevant_chunk_ids = [c.chunk_id for c in chunks if c.chunk_type in {"abstract", "section", "method"}][:8]

        card = PaperCard(
            card_id=new_knowledge_card_id(),
            document_id=document.document_id,
            title=title,
            authors=list(meta.authors),
            year=meta.year,
            venue=meta.venue,
            asset_type=meta.asset_types[0] if meta.asset_types else None,
            fault_types=list(meta.fault_types),
            methods=list(meta.methods),
            signal_types=list(meta.signal_types),
            operating_conditions=list(meta.operating_conditions),
            main_findings=[],
            limitations=[],
            required_inputs=[],
            validated_on=validated_on,
            relevance_tags=list({*meta.fault_types, *meta.methods}),
            source_chunk_ids=relevant_chunk_ids,
            confidence=confidence,
            created_at=utcnow_naive(),
        )
        return [card]

    @staticmethod
    def _map_validation(evidence_level: str) -> str:
        valid = {"simulation", "lab_seeded_fault", "industrial_case", "review", "unknown"}
        return evidence_level if evidence_level in valid else "unknown"
