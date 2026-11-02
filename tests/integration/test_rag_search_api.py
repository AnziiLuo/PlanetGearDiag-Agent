from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.main import app


def test_document_ingest_text_and_search_round_trip():
    client = TestClient(app)
    body = {
        "filename": "envelope.md",
        "text": (
            "Envelope spectrum is suitable for periodic impulse detection in "
            "planetary gearboxes. Limitation: ordinary FFT under variable speed "
            "produces spurious peaks and is not applicable. Spectral kurtosis "
            "selects the optimal band."
        ),
        "metadata": {
            "document_type": "paper",
            "title": "Envelope spectrum note",
            "asset_types": ["planetary_gearbox"],
            "methods": ["envelope_spectrum"],
            "operating_conditions": ["constant_speed"],
            "evidence_level": "lab_seeded_fault",
        },
        "document_type": "paper",
    }
    res = client.post("/api/documents/ingest_text", json=body)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["n_chunks"] >= 1
    document_id = data["document"]["document_id"]

    list_res = client.get("/api/documents")
    assert list_res.status_code == 200
    assert any(doc["document_id"] == document_id for doc in list_res.json()["documents"])

    cards_res = client.get("/api/knowledge-cards")
    assert cards_res.status_code == 200
    assert isinstance(cards_res.json()["cards"], list)

    search_res = client.post(
        "/api/rag/search",
        json={
            "purpose": "failure_feature",
            "query_text": "planetary gearbox envelope spectrum limitation",
            "session_context": {
                "asset_type": "planetary_gearbox",
                "quality_state": {"speed_condition": "variable"},
            },
            "top_k": 3,
        },
    )
    assert search_res.status_code == 200, search_res.text
    payload = search_res.json()
    assert isinstance(payload["items"], list)


def test_method_applicability_endpoint_returns_score_and_claims():
    client = TestClient(app)
    client.post(
        "/api/documents/ingest_text",
        json={
            "filename": "envelope.md",
            "text": (
                "Envelope spectrum requires band selection. Under variable speed "
                "conditions, ordinary spectrum analysis is not applicable; use "
                "order tracking instead."
            ),
            "metadata": {
                "document_type": "paper",
                "title": "Envelope spectrum applicability",
                "asset_types": ["planetary_gearbox"],
                "methods": ["envelope_spectrum"],
                "operating_conditions": ["constant_speed"],
                "evidence_level": "lab_seeded_fault",
            },
            "document_type": "paper",
        },
    )
    res = client.post(
        "/api/rag/method-applicability",
        json={
            "session_id": "DS_api",
            "method_name": "envelope_spectrum",
            "diagnostic_question": "Should we use envelope spectrum here?",
            "asset_context": {"asset_type": "planetary_gearbox"},
            "quality_state": {"speed_condition": "variable"},
        },
    )
    assert res.status_code == 200, res.text
    payload = res.json()
    assert "applicability_score" in payload
    assert isinstance(payload["rag_claims"], list)


def test_claim_verification_endpoint_round_trip():
    client = TestClient(app)
    ingest = client.post(
        "/api/documents/ingest_text",
        json={
            "filename": "limit.md",
            "text": (
                "Ordinary FFT is not applicable when the rotational speed varies. "
                "Under variable speed conditions, the spectral peaks of fixed-frequency "
                "components smear into broader regions, so direct frequency-domain "
                "diagnosis becomes unreliable. Envelope analysis alone produces "
                "spurious peaks unless angular resampling or order tracking is "
                "applied beforehand. Practitioners are advised to switch to order "
                "spectrum or order envelope spectrum in such conditions."
            ),
            "metadata": {
                "document_type": "paper",
                "title": "Variable speed limitation",
                "asset_types": ["planetary_gearbox"],
                "methods": ["fft_spectrum"],
                "operating_conditions": ["variable"],
            },
            "document_type": "paper",
        },
    )
    document_id = ingest.json()["document"]["document_id"]
    doc = client.get(f"/api/documents/{document_id}").json()
    chunk_ids = [chunk["chunk_id"] for chunk in doc["chunks"]]
    assert chunk_ids

    verify = client.post(
        "/api/claim-verification/verify",
        json={
            "claim_text": "Ordinary FFT under variable speed is not reliable.",
            "source_chunk_ids": chunk_ids,
        },
    )
    assert verify.status_code == 200, verify.text
    body = verify.json()
    assert body["status"] in {"supported", "partially_supported", "unsupported", "insufficient_context", "contradicted"}
