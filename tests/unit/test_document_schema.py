from __future__ import annotations

from datetime import datetime, timezone

from schemas.chunk_schema import DocumentChunk
from schemas.document_schema import DocumentMetadata, DocumentRecord
from schemas.knowledge_card_schema import (
    CaseCard,
    FaultFeatureCard,
    FormulaCard,
    LimitationCard,
    MethodCard,
    PaperCard,
)
from schemas.rag_claim_schema import ApplicabilityAssessment, RAGClaim
from schemas.retrieval_schema import RetrievalQuery, RetrievalResult, RetrievedItem


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def test_document_record_round_trip():
    metadata = DocumentMetadata(
        title="Planetary gearbox fault diagnosis using envelope analysis",
        authors=["A", "B"],
        year=2022,
        document_type="paper",
        asset_types=["planetary_gearbox"],
        fault_types=["planet_gear_local_fault"],
        methods=["envelope_spectrum"],
        operating_conditions=["constant_speed"],
        evidence_level="lab_seeded_fault",
    )
    record = DocumentRecord(
        document_id="DOC_test",
        filename="paper.pdf",
        file_uri="memory://paper.pdf",
        file_hash="abc",
        document_type="paper",
        metadata=metadata,
        parse_status="parsed",
        chunk_status="pending",
        embedding_status="pending",
        created_at=_now(),
    )
    assert record.metadata.asset_types == ["planetary_gearbox"]
    serialized = record.model_dump(mode="json")
    assert serialized["metadata"]["evidence_level"] == "lab_seeded_fault"


def test_chunk_schema_defaults():
    chunk = DocumentChunk(
        chunk_id="CHUNK_test",
        document_id="DOC_test",
        text="hello world",
        created_at=_now(),
    )
    assert chunk.chunk_type == "generic"
    assert chunk.bm25_indexed is False


def test_method_card_typed_roundtrip():
    card = MethodCard(
        card_id="CARD_m",
        method_name="envelope_spectrum",
        document_id="DOC_test",
        applicable_conditions=["constant_speed"],
        limitations=["band selection required"],
        related_skills=["envelope_spectrum"],
        confidence=0.6,
        created_at=_now(),
    )
    assert card.card_type == "method_card"
    assert card.method_name == "envelope_spectrum"


def test_rag_claim_with_applicability():
    claim = RAGClaim(
        rag_claim_id="RAGC_1",
        claim_type="method_applicability",
        claim_text="ordinary FFT can be unreliable under variable speed",
        source_chunk_ids=["CHUNK_1"],
        applicability=ApplicabilityAssessment(
            applicability_score=0.55,
            mismatch_reasons=["operating_condition_mismatch"],
        ),
        confidence=0.55,
        created_at=_now(),
    )
    serialized = claim.model_dump()
    assert serialized["applicability"]["applicability_score"] == 0.55
    assert serialized["claim_type"] == "method_applicability"


def test_retrieval_result_typing():
    item = RetrievedItem(
        item_id="x",
        item_type="chunk",
        chunk_id="CHUNK_1",
        document_id="DOC_1",
        text="example",
        final_score=0.42,
    )
    query = RetrievalQuery(
        query_id="RQ_1",
        purpose="failure_feature",
        query_text="planet gear fault",
        created_at=_now(),
    )
    result = RetrievalResult(query_id=query.query_id, purpose=query.purpose, items=[item], retrieval_mode="hybrid", created_at=_now())
    assert result.items[0].chunk_id == "CHUNK_1"


def test_paper_card_card_type_is_locked():
    card = PaperCard(
        card_id="CARD_p",
        document_id="DOC_x",
        title="Sample",
        created_at=_now(),
    )
    assert card.card_type == "paper_card"


def test_fault_feature_card_defaults():
    card = FaultFeatureCard(
        card_id="CARD_ff",
        fault_type="planet_gear_local_fault",
        created_at=_now(),
    )
    assert card.asset_type == "planetary_gearbox"
    assert card.card_type == "fault_feature_card"


def test_formula_card_serialization():
    card = FormulaCard(
        card_id="CARD_fm",
        formula_name="gear_mesh_frequency",
        formula_text="f_gmf = Z_s |f_s - f_c|",
        variables={"Z_s": "sun teeth"},
        created_at=_now(),
    )
    payload = card.model_dump()
    assert payload["formula_text"].startswith("f_gmf")


def test_case_card_required_asset_type():
    card = CaseCard(
        card_id="CARD_cs",
        asset_type="planetary_gearbox",
        fault_label="planet_gear_pitting",
        created_at=_now(),
    )
    assert card.fault_label == "planet_gear_pitting"


def test_limitation_card_minimal():
    card = LimitationCard(
        card_id="CARD_lm",
        method_name="envelope_spectrum",
        limitation_text="band selection critical",
        created_at=_now(),
    )
    assert card.method_name == "envelope_spectrum"
