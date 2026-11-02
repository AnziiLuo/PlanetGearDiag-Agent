from __future__ import annotations

import re
from copy import deepcopy

from core.ids import new_chunk_id
from rag.chunking.base_chunker import BaseChunker, approximate_token_count, utcnow_naive
from schemas.chunk_schema import DocumentChunk


_FORMULA_HINT_RE = re.compile(
    r"(=|≈|∝|∑|∏|∫|f_|Z_|ω|\bGMF\b|\bBPFO\b|\bBPFI\b|\bFTF\b)",
    re.IGNORECASE,
)


class FormulaChunker(BaseChunker):
    """Pulls out paragraphs that look like formula contexts.

    The output ``chunk_type`` is ``formula``. We deliberately keep the
    surrounding sentences (rather than just the equation line) so the formula
    card builder has enough context to extract variables and assumptions.
    """

    def __init__(self, surrounding_tokens: int = 250) -> None:
        self.surrounding_tokens = surrounding_tokens

    def chunk(self, document_id: str, text: str, metadata: dict | None = None) -> list[DocumentChunk]:
        if not text or not text.strip():
            return []
        metadata = metadata or {}
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
        chunks: list[DocumentChunk] = []

        for index, paragraph in enumerate(paragraphs):
            if not _FORMULA_HINT_RE.search(paragraph):
                continue
            window = self._collect_window(paragraphs, index)
            if not window:
                continue
            chunk_text = "\n\n".join(window)
            chunks.append(
                DocumentChunk(
                    chunk_id=new_chunk_id(),
                    document_id=document_id,
                    chunk_type="formula",
                    text=chunk_text,
                    token_count=approximate_token_count(chunk_text),
                    metadata={**deepcopy(metadata), "formula_anchor_index": index},
                    created_at=utcnow_naive(),
                )
            )
        return chunks

    def _collect_window(self, paragraphs: list[str], index: int) -> list[str]:
        budget = self.surrounding_tokens
        before: list[str] = []
        after: list[str] = []
        running = approximate_token_count(paragraphs[index])
        i = index - 1
        while i >= 0 and running < budget:
            before.insert(0, paragraphs[i])
            running += approximate_token_count(paragraphs[i])
            i -= 1
        j = index + 1
        running = 0
        while j < len(paragraphs) and running < budget:
            after.append(paragraphs[j])
            running += approximate_token_count(paragraphs[j])
            j += 1
        return before + [paragraphs[index]] + after
