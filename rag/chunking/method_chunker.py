from __future__ import annotations

import re
from copy import deepcopy

from core.ids import new_chunk_id
from rag.chunking.base_chunker import BaseChunker, approximate_token_count, utcnow_naive
from schemas.chunk_schema import DocumentChunk


_DEFAULT_KEYWORDS: tuple[str, ...] = (
    "envelope spectrum",
    "envelope analysis",
    "spectral kurtosis",
    "kurtogram",
    "order tracking",
    "computed order tracking",
    "time synchronous averaging",
    "TSA",
    "cyclostationary",
    "cepstrum",
    "planetary gearbox",
    "gear mesh frequency",
    "GMF",
    "sideband",
)


class MethodChunker(BaseChunker):
    """Marks paragraphs that discuss known DSP methods as ``method`` chunks."""

    def __init__(self, trigger_keywords: list[str] | tuple[str, ...] | None = None) -> None:
        self.trigger_keywords = tuple(trigger_keywords or _DEFAULT_KEYWORDS)

    def chunk(self, document_id: str, text: str, metadata: dict | None = None) -> list[DocumentChunk]:
        if not text or not text.strip():
            return []
        metadata = metadata or {}
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
        chunks: list[DocumentChunk] = []
        for paragraph in paragraphs:
            matched = self._matched_keywords(paragraph)
            if not matched:
                continue
            chunks.append(
                DocumentChunk(
                    chunk_id=new_chunk_id(),
                    document_id=document_id,
                    chunk_type="method",
                    text=paragraph,
                    token_count=approximate_token_count(paragraph),
                    metadata={**deepcopy(metadata), "matched_method_keywords": matched},
                    created_at=utcnow_naive(),
                )
            )
        return chunks

    def _matched_keywords(self, text: str) -> list[str]:
        lowered = text.lower()
        return [kw for kw in self.trigger_keywords if kw.lower() in lowered]
