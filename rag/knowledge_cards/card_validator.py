from __future__ import annotations

from typing import Sequence


_VALID_METHODS = {
    "envelope_spectrum",
    "spectral_kurtosis",
    "order_spectrum",
    "order_envelope_spectrum",
    "tsa",
    "tsa_residual",
    "cepstrum",
    "fft_spectrum",
    "gmf_sideband_detector",
    "peak_to_theory_matcher",
}

_VALID_FAULT_TYPES = {
    "planet_gear_local_fault",
    "planet_gear_pitting",
    "sun_gear_fault",
    "ring_gear_fault",
    "bearing_inner_race_fault",
    "bearing_outer_race_fault",
    "bearing_rolling_element_fault",
    "looseness",
    "misalignment",
    "imbalance",
}


class CardValidator:
    """Light-weight validation that flags cards rather than rejecting silently."""

    def validate(self, card) -> list[str]:
        warnings: list[str] = []
        card_id = getattr(card, "card_id", None)
        if not card_id:
            warnings.append("missing_card_id")

        method_name = getattr(card, "method_name", None)
        if method_name and method_name not in _VALID_METHODS:
            warnings.append(f"unknown_method_name:{method_name}")

        fault_type = getattr(card, "fault_type", None)
        if fault_type and fault_type not in _VALID_FAULT_TYPES:
            warnings.append(f"unknown_fault_type:{fault_type}")

        source_chunks: Sequence[str] = getattr(card, "source_chunk_ids", []) or []
        source_docs: Sequence[str] = getattr(card, "source_document_ids", []) or []
        if not source_chunks and not source_docs:
            warnings.append("no_source_grounding")

        confidence = getattr(card, "confidence", None)
        if confidence is not None and (confidence < 0 or confidence > 1):
            warnings.append("confidence_out_of_range")

        if hasattr(card, "applicable_conditions") and not card.applicable_conditions:
            warnings.append("empty_applicable_conditions")

        return warnings
