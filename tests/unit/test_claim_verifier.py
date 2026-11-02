from __future__ import annotations

from rag.grounding.claim_verifier import ClaimVerifier


def test_supported_when_terms_overlap():
    verifier = ClaimVerifier()
    result = verifier.verify(
        claim_text="Envelope spectrum requires careful band selection in planetary gearbox diagnosis.",
        source_texts=[
            "In planetary gearbox diagnosis, envelope spectrum analysis requires careful band selection.",
        ],
    )
    assert result.status == "supported"
    assert result.confidence > 0.3


def test_insufficient_when_no_overlap():
    verifier = ClaimVerifier()
    result = verifier.verify(
        claim_text="Spectral kurtosis identifies the optimal band.",
        source_texts=["Cooking pasta uses boiling water and salt."],
    )
    assert result.status in {"insufficient_context", "unsupported"}


def test_partial_when_partial_overlap():
    verifier = ClaimVerifier()
    result = verifier.verify(
        claim_text="Envelope spectrum requires demodulation band selection and stable speed.",
        source_texts=[
            "Demodulation step uses envelope analysis. Bearing fault detection.",
        ],
    )
    assert result.status in {"partially_supported", "supported"}


def test_contradiction_signal_lowers_status():
    verifier = ClaimVerifier()
    result = verifier.verify(
        claim_text="Envelope analysis works perfectly under variable speed.",
        source_texts=[
            "Envelope analysis fails when the speed varies; ordinary spectrum should not be used.",
        ],
    )
    assert result.status in {"contradicted", "partially_supported", "unsupported"}
