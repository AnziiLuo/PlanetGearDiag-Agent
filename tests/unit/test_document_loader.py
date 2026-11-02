from __future__ import annotations

from pathlib import Path

import pytest

from rag.document_ingestion.case_record_loader import CaseRecordLoader
from rag.document_ingestion.html_loader import HtmlLoader
from rag.document_ingestion.ingest_documents import DocumentIngestService
from rag.document_ingestion.markdown_loader import MarkdownLoader
from rag.document_ingestion.metadata_normalizer import MetadataNormalizer


def test_markdown_loader_round_trip(tmp_path: Path):
    p = tmp_path / "note.md"
    p.write_text("# Title\n\nbody text", encoding="utf-8")
    loader = MarkdownLoader()
    assert loader.can_load(p) is True
    doc = loader.load(p)
    assert "Title" in doc.text
    assert doc.metadata["filename"] == "note.md"


def test_html_loader_strips_tags(tmp_path: Path):
    p = tmp_path / "note.html"
    p.write_text("<html><body><h1>Hello</h1><p>world</p></body></html>", encoding="utf-8")
    loader = HtmlLoader()
    assert loader.can_load(p)
    doc = loader.load(p)
    assert "Hello" in doc.text
    assert "<h1>" not in doc.text


def test_case_record_loader_json(tmp_path: Path):
    p = tmp_path / "case.json"
    p.write_text(
        '{"case_id":"CASE_1","asset_type":"planetary_gearbox","fault_label":"planet_gear_pitting",'
        '"observed_features":["envelope_periodic_impulse"]}',
        encoding="utf-8",
    )
    loader = CaseRecordLoader()
    doc = loader.load(p)
    assert doc.metadata["document_type"] == "case_record"
    assert "planet_gear_pitting" in doc.text
    assert doc.metadata["case_record"]["case_id"] == "CASE_1"


def test_metadata_normalizer_aliases_document_type():
    raw = {
        "document_type": "Research_paper",
        "asset_types": "planetary_gearbox, rotating_machinery",
        "year": 2021,
    }
    normalized = MetadataNormalizer().normalize(raw)
    assert normalized.document_type == "paper"
    assert "planetary_gearbox" in normalized.asset_types
    assert normalized.year == 2021


def test_ingest_service_unknown_format_raises(tmp_path: Path):
    p = tmp_path / "data.bin"
    p.write_bytes(b"garbage")
    service = DocumentIngestService()
    with pytest.raises(ValueError):
        service.ingest_path(p)


def test_ingest_service_text_path(tmp_path: Path):
    p = tmp_path / "note.md"
    p.write_text("# Heading\n\nplanetary gearbox envelope spectrum analysis.", encoding="utf-8")
    service = DocumentIngestService()
    record, loaded = service.ingest_path(
        p,
        raw_metadata={"document_type": "paper", "title": "Test"},
    )
    assert record.document_type == "paper"
    assert "envelope" in loaded.text
    assert record.parse_status == "parsed"
