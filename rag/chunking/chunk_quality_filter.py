from __future__ import annotations

import re

from rag.chunking.base_chunker import approximate_token_count
from schemas.chunk_schema import DocumentChunk


_NON_PRINTABLE_RE = re.compile(r"[^\x09\x0A\x0D\x20-\x7E一-鿿]")


class ChunkQualityFilter:
    """Drop or relabel low-quality chunks.

    - Tiny chunks (below ``min_tokens``) are removed entirely.
    - Reference-list chunks are kept but relabeled ``reference``.
    - Chunks with high non-printable ratio are marked low_quality in metadata.
    """

    def __init__(self, min_tokens: int = 30, garbage_ratio_threshold: float = 0.35) -> None:
        self.min_tokens = min_tokens
        self.garbage_ratio_threshold = garbage_ratio_threshold

    def filter(self, chunks: list[DocumentChunk]) -> list[DocumentChunk]:
        kept: list[DocumentChunk] = []
        for chunk in chunks:
            text = chunk.text or ""
            tokens = chunk.token_count or approximate_token_count(text)
            # Case-typed chunks come from structured records and may be terse;
            # don't drop them on token count.
            if chunk.chunk_type != "case" and tokens < self.min_tokens:
                continue

            chunk_with_flags = chunk
            if self._looks_like_references(text):
                chunk_with_flags = chunk_with_flags.model_copy(update={"chunk_type": "reference"})

            ratio = self._garbage_ratio(text)
            if ratio > self.garbage_ratio_threshold:
                metadata = dict(chunk_with_flags.metadata or {})
                metadata["low_quality"] = True
                metadata["garbage_ratio"] = round(ratio, 3)
                chunk_with_flags = chunk_with_flags.model_copy(update={"metadata": metadata})
            kept.append(chunk_with_flags)
        return kept

    @staticmethod
    def _looks_like_references(text: str) -> bool:
        head = text.strip().lower()[:80]
        return head.startswith("references") or head.startswith("bibliography")

    @staticmethod
    def _garbage_ratio(text: str) -> float:
        if not text:
            return 0.0
        garbage = len(_NON_PRINTABLE_RE.findall(text))
        return garbage / max(len(text), 1)
