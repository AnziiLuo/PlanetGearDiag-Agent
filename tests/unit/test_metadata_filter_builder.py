from __future__ import annotations

from rag.retrieval.metadata_filter_builder import MetadataFilterBuilder


def test_filter_builder_includes_asset_and_speed():
    builder = MetadataFilterBuilder()
    filters = builder.build(
        {
            "asset_type": "planetary_gearbox",
            "quality_state": {"speed_condition": "variable"},
            "selected_skill_name": "envelope_spectrum",
        },
        purpose="method_applicability",
    )
    assert "planetary_gearbox" in filters["asset_types"]
    assert "variable" in filters["operating_conditions"]
    assert filters["methods"] == ["envelope_spectrum"]


def test_filter_builder_formula_purpose_filters_chunk_types():
    filters = MetadataFilterBuilder().build({}, purpose="formula")
    assert filters["chunk_types"] == ["formula"]


def test_filter_builder_case_purpose_filters_chunk_types():
    filters = MetadataFilterBuilder().build({}, purpose="case_similarity")
    assert filters["chunk_types"] == ["case"]
