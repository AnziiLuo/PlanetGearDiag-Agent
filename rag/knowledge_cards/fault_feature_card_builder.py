from __future__ import annotations

from datetime import datetime, timezone

from core.ids import new_knowledge_card_id
from schemas.chunk_schema import DocumentChunk
from schemas.document_schema import DocumentRecord
from schemas.knowledge_card_schema import FaultFeatureCard


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


_DEFAULT_FEATURE_HINTS: dict[str, list[str]] = {
    "planet_gear_local_fault": [
        "periodic impacts",
        "GMF sideband modulation",
        "planet-related order-domain features",
    ],
    "sun_gear_fault": [
        "sun gear order peaks",
        "sideband around sun mesh frequency",
    ],
    "ring_gear_fault": [
        "ring gear localized impulses",
        "asymmetric sidebands around GMF",
    ],
    "bearing_inner_race_fault": [
        "bearing inner race characteristic frequency",
        "BPFI envelope peak",
    ],
    "bearing_outer_race_fault": [
        "bearing outer race characteristic frequency",
        "BPFO envelope peak",
    ],
}

_CONFUSING_FACTORS: dict[str, list[str]] = {
    "planet_gear_local_fault": [
        "planet bearing fault",
        "transfer path modulation",
        "load fluctuation",
    ],
    "sun_gear_fault": ["resonance around sun mesh"],
    "ring_gear_fault": ["transfer path modulation"],
}


class FaultFeatureCardBuilder:
    """Builds FaultFeatureCard from document metadata.fault_types.

    Rule-based version: each declared fault type gets one card seeded with
    typical features and confusing factors so the agent has a baseline even
    before LLM-driven extraction is plugged in.
    """

    def build(self, document: DocumentRecord, chunks: list[DocumentChunk]) -> list[FaultFeatureCard]:
        cards: list[FaultFeatureCard] = []
        meta = document.metadata
        if not meta.fault_types:
            return cards
        chunk_ids = [c.chunk_id for c in chunks][:8]
        asset_type = meta.asset_types[0] if meta.asset_types else "planetary_gearbox"
        for fault_type in meta.fault_types:
            features = list(_DEFAULT_FEATURE_HINTS.get(fault_type, []))
            confusing = list(_CONFUSING_FACTORS.get(fault_type, []))
            cards.append(
                FaultFeatureCard(
                    card_id=new_knowledge_card_id(),
                    fault_type=fault_type,
                    asset_type=asset_type,
                    expected_signal_features=features,
                    related_frequencies_or_orders=[],
                    useful_methods=list(meta.methods),
                    confusing_factors=confusing,
                    required_context=["operating_speed", "tachometer_or_estimated_speed"],
                    missing_evidence_risks=[],
                    source_document_ids=[document.document_id],
                    source_chunk_ids=chunk_ids,
                    confidence=0.55,
                    created_at=utcnow_naive(),
                )
            )
        return cards
