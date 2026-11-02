from __future__ import annotations

from datetime import datetime, timezone

from rag.knowledge_cards.card_builder import KnowledgeCardBuilder
from rag.knowledge_cards.method_card_builder import MethodCardBuilder
from schemas.chunk_schema import DocumentChunk
from schemas.document_schema import DocumentMetadata, DocumentRecord


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _document() -> DocumentRecord:
    return DocumentRecord(
        document_id="DOC_t",
        filename="paper.md",
        file_uri="memory://paper",
        file_hash="hash",
        document_type="paper",
        metadata=DocumentMetadata(
            title="Envelope spectrum for planetary gearbox",
            authors=["Author"],
            year=2022,
            document_type="paper",
            asset_types=["planetary_gearbox"],
            fault_types=["planet_gear_local_fault"],
            methods=["envelope_spectrum"],
            operating_conditions=["constant_speed"],
            evidence_level="lab_seeded_fault",
        ),
        parse_status="parsed",
        chunk_status="chunked",
        embedding_status="pending",
        created_at=_now(),
    )


def _chunks() -> list[DocumentChunk]:
    return [
        DocumentChunk(
            chunk_id="CHUNK_method",
            document_id="DOC_t",
            chunk_type="method",
            text=(
                "Envelope spectrum is useful for extracting periodic impulsive faults "
                "but requires appropriate band selection. It is not applicable when the "
                "speed varies significantly without order tracking."
            ),
            token_count=40,
            created_at=_now(),
        ),
        DocumentChunk(
            chunk_id="CHUNK_formula",
            document_id="DOC_t",
            chunk_type="formula",
            text="f_gmf = Z_s |f_s - f_c|",
            token_count=10,
            created_at=_now(),
        ),
        DocumentChunk(
            chunk_id="CHUNK_section",
            document_id="DOC_t",
            chunk_type="section",
            text="Long enough section text about planetary gearbox diagnostics that exceeds the threshold count",
            token_count=20,
            created_at=_now(),
        ),
    ]


def test_method_card_builder_extracts_envelope_card():
    cards = MethodCardBuilder().build("DOC_t", _chunks())
    by_method = {c.method_name: c for c in cards}
    assert "envelope_spectrum" in by_method
    card = by_method["envelope_spectrum"]
    assert "envelope_spectrum" in card.related_skills
    assert any("band" in lim.lower() or "applicable" in lim.lower() or "speed" in lim.lower() for lim in card.limitations)


def test_paper_and_method_cards_built_via_orchestrator():
    cards, warnings = KnowledgeCardBuilder().build_cards_for_document(_document(), _chunks())
    types = {c.card_type for c in cards}
    assert "paper_card" in types
    assert "method_card" in types
    assert "formula_card" in types
    # warnings list — should be a list (even if empty)
    assert isinstance(warnings, list)


def test_paper_card_uses_metadata_evidence_level():
    cards, _ = KnowledgeCardBuilder().build_cards_for_document(_document(), _chunks())
    paper = next(c for c in cards if c.card_type == "paper_card")
    assert paper.validated_on == "lab_seeded_fault"
