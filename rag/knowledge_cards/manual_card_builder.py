from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_knowledge_card_id
from schemas.chunk_schema import DocumentChunk
from schemas.document_schema import DocumentRecord
from schemas.knowledge_card_schema import ManualCard


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ManualCardBuilder:
    def build(self, document: DocumentRecord, chunks: list[DocumentChunk]) -> list[ManualCard]:
        if document.document_type != "manual":
            return []
        meta = document.metadata
        asset_type = meta.asset_types[0] if meta.asset_types else "planetary_gearbox"
        return [
            ManualCard(
                card_id=new_knowledge_card_id(),
                document_id=document.document_id,
                asset_type=asset_type,
                manufacturer_or_source=meta.notes,
                sensor_layout=[],
                maintenance_instructions=[],
                operating_limits=[],
                source_chunk_ids=[c.chunk_id for c in chunks][:10],
                created_at=utcnow_naive(),
            )
        ]
