from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_knowledge_card_id
from schemas.chunk_schema import DocumentChunk
from schemas.document_schema import DocumentRecord
from schemas.knowledge_card_schema import CaseCard


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CaseCardBuilder:
    """Build a CaseCard from a case_record document.

    The case record dict (loaded by ``CaseRecordLoader``) is stored on the
    chunk metadata under the key ``case_record``.
    """

    def build(self, document: DocumentRecord, chunks: list[DocumentChunk]) -> list[CaseCard]:
        if document.document_type != "case_record":
            return []
        record = self._extract_record(document, chunks)
        if not record:
            return []
        chunk_ids = [c.chunk_id for c in chunks if c.chunk_type == "case"]
        meta = document.metadata
        asset_type = record.get("asset_type") or (meta.asset_types[0] if meta.asset_types else "planetary_gearbox")
        card = CaseCard(
            card_id=new_knowledge_card_id(),
            case_id=record.get("case_id"),
            asset_type=asset_type,
            gear_config=record.get("gear_config", {}) or {},
            operating_condition=record.get("operating_condition"),
            signal_types=list(record.get("signal_types", []) or []),
            fault_label=record.get("fault_label"),
            severity=record.get("severity"),
            observed_features=list(record.get("observed_features", []) or []),
            effective_methods=list(record.get("effective_methods", []) or []),
            misleading_methods=list(record.get("misleading_methods", []) or []),
            expert_notes=list(record.get("expert_notes", []) or []),
            fault_label_source=record.get("fault_label_source"),
            inspection_confirmed=record.get("inspection_confirmed"),
            expert_verified=record.get("expert_verified"),
            confidence=float(record.get("confidence", 0.6)) if record.get("confidence") is not None else 0.6,
            source_document_ids=[document.document_id],
            source_chunk_ids=chunk_ids,
            created_at=utcnow_naive(),
        )
        return [card]

    @staticmethod
    def _extract_record(document: DocumentRecord, chunks: list[DocumentChunk]) -> dict | None:
        for chunk in chunks:
            metadata = chunk.metadata or {}
            record = metadata.get("case_record")
            if isinstance(record, dict):
                return record
        return None
