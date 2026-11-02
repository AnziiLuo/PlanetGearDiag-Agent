from __future__ import annotations

import re

from core.ids import new_chunk_id
from rag.chunking.base_chunker import BaseChunker, approximate_token_count, utcnow_naive
from schemas.chunk_schema import DocumentChunk


_HEADING_RE = re.compile(
    r"^\s*(#{1,6}\s+.+|(\d+(?:\.\d+)*)\s+[A-Za-z一-龥].+)\s*$",
    re.MULTILINE,
)


class SectionChunker(BaseChunker):
    """阶段六:按章节切分的 chunker。

    立场(规划 10.2 节):
    - 走段落迭代,遇到 Markdown ``#`` 或论文式编号(``1.``、``1.1``)就开新 chunk;
    - 段落累积到 token 预算上限也会切;
    - 解析失败时把整篇当一个 chunk 返回,避免阻塞下游。

    输出 chunk 字段:
    - ``chunk_type='section'``
    - ``section_title``: 当前章节的标题(便于 RAGClaim 引用人读)
    - ``token_count``  : 使用 ``approximate_token_count`` 粗估
    """

    def __init__(self, max_tokens: int = 700, overlap_tokens: int = 100) -> None:
        self.max_tokens = max_tokens
        self.overlap_tokens = max(0, overlap_tokens)

    def chunk(self, document_id: str, text: str, metadata: dict | None = None) -> list[DocumentChunk]:
        if not text or not text.strip():
            return []
        metadata = metadata or {}
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
        chunks: list[DocumentChunk] = []
        buffer: list[str] = []
        token_count = 0
        current_section: str | None = None
        carry_over: list[str] = []

        for paragraph in paragraphs:
            if _HEADING_RE.match(paragraph):
                if buffer:
                    chunks.append(self._make_chunk(document_id, buffer, current_section, metadata))
                    carry_over = self._tail(buffer)
                    buffer = list(carry_over)
                    token_count = sum(approximate_token_count(p) for p in buffer)
                current_section = paragraph
                continue

            paragraph_tokens = approximate_token_count(paragraph)
            if token_count + paragraph_tokens > self.max_tokens and buffer:
                chunks.append(self._make_chunk(document_id, buffer, current_section, metadata))
                carry_over = self._tail(buffer)
                buffer = list(carry_over)
                token_count = sum(approximate_token_count(p) for p in buffer)

            buffer.append(paragraph)
            token_count += paragraph_tokens

        if buffer:
            chunks.append(self._make_chunk(document_id, buffer, current_section, metadata))

        return chunks

    def _tail(self, buffer: list[str]) -> list[str]:
        if self.overlap_tokens <= 0 or not buffer:
            return []
        running = 0
        tail: list[str] = []
        for paragraph in reversed(buffer):
            tokens = approximate_token_count(paragraph)
            if running + tokens > self.overlap_tokens and tail:
                break
            tail.insert(0, paragraph)
            running += tokens
            if running >= self.overlap_tokens:
                break
        return tail

    @staticmethod
    def _make_chunk(
        document_id: str,
        buffer: list[str],
        section_title: str | None,
        metadata: dict,
    ) -> DocumentChunk:
        chunk_text = "\n\n".join(buffer)
        return DocumentChunk(
            chunk_id=new_chunk_id(),
            document_id=document_id,
            chunk_type="section",
            section_title=section_title,
            text=chunk_text,
            token_count=approximate_token_count(chunk_text),
            metadata=dict(metadata),
            created_at=utcnow_naive(),
        )
