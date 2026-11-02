from __future__ import annotations

from rag.grounding.applicability_checker import ApplicabilityChecker
from schemas.retrieval_schema import RetrievedItem


def _item(metadata: dict, score: float = 0.6) -> RetrievedItem:
    return RetrievedItem(
        item_id="x",
        item_type="chunk",
        chunk_id="CHUNK",
        document_id="DOC",
        text="example",
        metadata=metadata,
        final_score=score,
    )


def test_score_drops_when_asset_type_mismatches():
    item = _item(
        {
            "asset_types": ["fixed_axis_gearbox"],
            "operating_conditions": ["constant_speed"],
            "methods": ["fft_spectrum"],
        }
    )
    session = {
        "asset_type": "planetary_gearbox",
        "quality_state": {"speed_condition": "variable"},
    }
    result = ApplicabilityChecker().assess(item, session, method_name="fft_spectrum")
    assert "asset_type_mismatch" in result.mismatch_reasons
    assert "operating_condition_mismatch" in result.mismatch_reasons
    assert result.applicability_score < 0.6


def test_score_increases_on_full_match():
    item = _item(
        {
            "asset_types": ["planetary_gearbox"],
            "operating_conditions": ["constant_speed"],
            "methods": ["envelope_spectrum"],
        }
    )
    session = {
        "asset_type": "planetary_gearbox",
        "quality_state": {"speed_condition": "constant_speed"},
    }
    result = ApplicabilityChecker().assess(item, session, method_name="envelope_spectrum")
    assert result.applicability_score > 0.6
    assert result.mismatch_reasons == []


def test_simulation_evidence_level_added_to_notes():
    item = _item(
        {
            "asset_types": ["planetary_gearbox"],
            "evidence_level": "simulation",
        }
    )
    session = {"asset_type": "planetary_gearbox"}
    result = ApplicabilityChecker().assess(item, session)
    assert "source_is_simulation_only" in result.notes
