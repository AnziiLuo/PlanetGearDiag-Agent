from __future__ import annotations

import re
from datetime import datetime, timezone

from core.ids import new_knowledge_card_id
from schemas.chunk_schema import DocumentChunk
from schemas.knowledge_card_schema import LimitationCard


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


_DEFAULT_LIMITATION_KEYWORDS: tuple[str, ...] = (
    "limitation",
    "drawback",
    "may fail",
    "not applicable",
    "spurious",
    "false peak",
    "smearing",
    "leakage",
    "局限",
    "不适用",
    "误判",
)


_METHOD_HINTS: dict[str, tuple[str, ...]] = {
    "envelope_spectrum": ("envelope spectrum", "envelope analysis"),
    "fft_spectrum": ("fft", "ordinary spectrum"),
    "order_spectrum": ("order spectrum", "order tracking"),
    "tsa": ("time synchronous averaging", "tsa"),
    "spectral_kurtosis": ("spectral kurtosis", "kurtogram"),
    "gmf_sideband_detector": ("gmf sideband", "sideband"),
}


class LimitationCardBuilder:
    """Mine limitation statements out of method/section chunks."""

    def __init__(self, keywords: tuple[str, ...] | None = None) -> None:
        self.keywords = keywords or _DEFAULT_LIMITATION_KEYWORDS

    def build(self, document_id: str, chunks: list[DocumentChunk]) -> list[LimitationCard]:
        cards: list[LimitationCard] = []
        for chunk in chunks:
            sentences = re.split(r"(?<=[\.\!\?。])\s+", chunk.text)
            for sentence in sentences:
                lower = sentence.lower()
                if not any(kw in lower for kw in self.keywords):
                    continue
                method = self._guess_method(sentence)
                cards.append(
                    LimitationCard(
                        card_id=new_knowledge_card_id(),
                        method_name=method,
                        evidence_type=None,
                        limitation_text=sentence.strip(),
                        affected_conditions=[],
                        risk_type=None,
                        recommended_mitigation=[],
                        related_skills=[method] if method else [],
                        source_document_ids=[document_id],
                        source_chunk_ids=[chunk.chunk_id],
                        created_at=utcnow_naive(),
                    )
                )
        return cards

    @staticmethod
    def _guess_method(sentence: str) -> str | None:
        lowered = sentence.lower()
        for method, hints in _METHOD_HINTS.items():
            if any(h in lowered for h in hints):
                return method
        return None
