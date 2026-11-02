from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone

from schemas.chunk_schema import DocumentChunk


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def approximate_token_count(text: str) -> int:
    """Word-based proxy for tokens — good enough for chunk-size budgeting."""
    return len([t for t in text.split() if t.strip()])


class BaseChunker(ABC):
    @abstractmethod
    def chunk(self, document_id: str, text: str, metadata: dict | None = None) -> list[DocumentChunk]:
        raise NotImplementedError
