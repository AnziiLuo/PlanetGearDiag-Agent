from __future__ import annotations

import re
from datetime import datetime, timezone

from core.ids import new_knowledge_card_id
from schemas.chunk_schema import DocumentChunk
from schemas.knowledge_card_schema import MethodCard


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


_METHOD_KEYWORDS: dict[str, tuple[str, ...]] = {
    "envelope_spectrum": ("envelope spectrum", "hilbert envelope", "demodulation"),
    "spectral_kurtosis": ("spectral kurtosis", "kurtogram"),
    "order_spectrum": ("order spectrum", "order tracking", "angular resampling"),
    "tsa": ("time synchronous averaging", "tsa"),
    "cepstrum": ("cepstrum", "quefrency"),
    "fft_spectrum": ("fast fourier transform", " fft "),
}


_INTENT_HINTS: dict[str, tuple[str, ...]] = {
    "envelope_spectrum": ("periodic_impulse_detection",),
    "spectral_kurtosis": ("band_selection_for_envelope", "transient_detection"),
    "order_spectrum": ("speed_invariant_analysis", "order_domain_diagnosis"),
    "tsa": ("gear_specific_diagnosis", "noise_suppression"),
    "cepstrum": ("harmonic_family_detection",),
    "fft_spectrum: ": ("frequency_overview",),
}


_REQUIRED_INPUTS: dict[str, tuple[str, ...]] = {
    "envelope_spectrum": ("vibration_signal", "demodulation_band"),
    "spectral_kurtosis": ("vibration_signal",),
    "order_spectrum": ("vibration_signal", "tachometer_or_speed_estimate"),
    "tsa": ("vibration_signal", "tachometer", "reference_shaft"),
    "cepstrum": ("vibration_signal",),
    "fft_spectrum": ("vibration_signal",),
}


_METHOD_TO_SKILL: dict[str, tuple[str, ...]] = {
    "envelope_spectrum": ("envelope_spectrum",),
    "spectral_kurtosis": ("spectral_kurtosis", "kurtogram"),
    "order_spectrum": ("order_spectrum", "order_envelope_spectrum"),
    "tsa": ("tsa_residual",),
    "cepstrum": ("cepstrum_analysis",),
    "fft_spectrum": ("welch_psd",),
}


_LIMITATION_PATTERNS: tuple[str, ...] = (
    r"limitation[s]?[:\.]?",
    r"drawback[s]?[:\.]?",
    r"may fail",
    r"is not (?:applicable|suitable)",
    r"should not be used",
    r"spurious",
    r"smearing",
    r"局限",
    r"不适用",
)


class MethodCardBuilder:
    """Build MethodCard records by scanning ``method``-typed chunks."""

    def __init__(
        self,
        method_keywords: dict[str, tuple[str, ...]] | None = None,
        method_to_skill: dict[str, tuple[str, ...]] | None = None,
    ) -> None:
        self.method_keywords = method_keywords or _METHOD_KEYWORDS
        self.method_to_skill = method_to_skill or _METHOD_TO_SKILL

    def build(self, document_id: str, chunks: list[DocumentChunk]) -> list[MethodCard]:
        if not chunks:
            return []
        method_chunk_map = self._group_by_method(chunks)
        cards: list[MethodCard] = []
        for method_name, related in method_chunk_map.items():
            if not related:
                continue
            joined = "\n".join(c.text for c in related[:4])
            limitations = self._extract_limitations(joined)
            applicable = self._extract_applicability(joined)
            cards.append(
                MethodCard(
                    card_id=new_knowledge_card_id(),
                    method_name=method_name,
                    document_id=document_id,
                    diagnostic_intents=list(_INTENT_HINTS.get(method_name, ())),
                    applicable_conditions=applicable,
                    contraindications=[],
                    required_inputs=list(_REQUIRED_INPUTS.get(method_name, ())),
                    optional_inputs=[],
                    expected_evidence_types=self._expected_evidence_types(method_name),
                    typical_outputs=[],
                    advantages=[],
                    limitations=limitations,
                    typical_failure_modes=[],
                    related_skills=list(self.method_to_skill.get(method_name, ())),
                    source_chunk_ids=[c.chunk_id for c in related],
                    confidence=0.55,
                    created_at=utcnow_naive(),
                )
            )
        return cards

    def _group_by_method(self, chunks: list[DocumentChunk]) -> dict[str, list[DocumentChunk]]:
        grouped: dict[str, list[DocumentChunk]] = {m: [] for m in self.method_keywords}
        for chunk in chunks:
            text_lc = chunk.text.lower()
            for method_name, keywords in self.method_keywords.items():
                if any(k in text_lc for k in keywords):
                    grouped[method_name].append(chunk)
        return grouped

    def _extract_limitations(self, text: str) -> list[str]:
        out: list[str] = []
        sentences = re.split(r"(?<=[\.\!\?。])\s+", text)
        for sentence in sentences:
            lower = sentence.lower()
            if any(re.search(pattern, lower) for pattern in _LIMITATION_PATTERNS):
                cleaned = sentence.strip()
                if cleaned and cleaned not in out:
                    out.append(cleaned)
            if len(out) >= 4:
                break
        return out

    def _extract_applicability(self, text: str) -> list[str]:
        sentences = re.split(r"(?<=[\.\!\?。])\s+", text)
        markers = ("suitable for", "applicable when", "useful for", "适合", "适用于")
        out: list[str] = []
        for sentence in sentences:
            lower = sentence.lower()
            if any(marker in lower for marker in markers):
                stripped = sentence.strip()
                if stripped and stripped not in out:
                    out.append(stripped)
            if len(out) >= 3:
                break
        return out

    @staticmethod
    def _expected_evidence_types(method_name: str) -> list[str]:
        return {
            "envelope_spectrum": ["envelope_periodic_impulse"],
            "spectral_kurtosis": ["transient_band_indicator"],
            "order_spectrum": ["order_envelope_periodic_impulse"],
            "tsa": ["tsa_residual_peak"],
            "cepstrum": ["harmonic_family"],
            "fft_spectrum": ["spectral_overview"],
        }.get(method_name, [])
