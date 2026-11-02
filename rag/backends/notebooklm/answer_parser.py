"""NotebookLM chat answer → pseudo-chunks 解析。

策略
----
- 默认 ``by_paragraph``: 按 ``\\n\\n`` 切段,每段一个伪 chunk;
- 备选 ``by_inline_citation``: 每个 ``[n]`` 切一段,与 source 的对应关系最清晰;
- inline_citations 通过正则解析: ``[1]`` / ``[1, 2]`` / ``[1][2]`` 都能识别。

输出
----
- ``ParsedAnswer.pseudo_chunks``  : ``list[RetrievedItem]``,可直接塞进 ``RetrievalResult.items``;
- ``ParsedAnswer.inline_citations``: ``list[InlineCitation]``,落 notebooklm_chats.inline_citations。

注意事项
--------
- ``RetrievedItem.metadata`` 由调用方(``NotebookLMRAGBackend``)注水,
  AnswerParser 不读 documents 表,保持纯函数;
- chunk_id 命名为 ``NLM_<source_id>_<segment_index>``,确保
  ``ApplicabilityChecker`` / ``RuleBasedReranker`` 仍能处理(但 NotebookLM 后端
  通常不再 rerank,直接按 NotebookLM 的顺序输出)。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from schemas.notebooklm_schema import InlineCitation
from schemas.retrieval_schema import RetrievedItem


_CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_BRACKET_GROUP_RE = re.compile(r"\[(\d+)\]")


@dataclass
class ParsedAnswer:
    """``AnswerParser.parse`` 的输出结构。"""

    answer_text: str
    pseudo_chunks: list[RetrievedItem]
    inline_citations: list[InlineCitation]


class AnswerParser:
    """把 NotebookLM chat 回应切成 ``RetrievedItem``。"""

    def __init__(
        self,
        *,
        strategy: str = "by_paragraph",
        max_pseudo_chunks: int = 8,
    ) -> None:
        if strategy not in {"by_paragraph", "by_inline_citation"}:
            raise ValueError(f"unknown answer segment strategy: {strategy!r}")
        self.strategy = strategy
        self.max_pseudo_chunks = max_pseudo_chunks

    def parse(
        self,
        *,
        answer_text: str,
        source_id_by_index: dict[int, str] | None = None,
        notebook_id: str | None = None,
        document_id_by_source: dict[str, str] | None = None,
    ) -> ParsedAnswer:
        """切分 + 引用解析。

        参数:
        - ``answer_text``           : NotebookLM chat 文本输出;
        - ``source_id_by_index``    : 当 NotebookLM 在 answer 里直接给 ``[1][2]`` 时,
          把编号映射到 source_id (调用方根据本次提交的 source_ids 序号建好后传入);
        - ``document_id_by_source`` : 反向映射,落到 InlineCitation.document_id;
        - ``notebook_id``           : 用于构造 chunk_id 前缀,可缺省。
        """
        text = answer_text or ""
        source_id_by_index = source_id_by_index or {}
        document_id_by_source = document_id_by_source or {}

        inline_citations = self._parse_inline_citations(
            text=text,
            source_id_by_index=source_id_by_index,
            document_id_by_source=document_id_by_source,
        )
        if self.strategy == "by_paragraph":
            segments = self._split_by_paragraph(text)
        else:
            segments = self._split_by_inline_citation(text)

        pseudo_chunks: list[RetrievedItem] = []
        for idx, seg in enumerate(segments[: self.max_pseudo_chunks]):
            seg_indices = self._collect_indices(seg)
            primary_source_id = (
                source_id_by_index.get(seg_indices[0]) if seg_indices else None
            )
            chunk_id = self._build_chunk_id(notebook_id, primary_source_id, idx)
            document_id = document_id_by_source.get(primary_source_id) if primary_source_id else None
            pseudo_chunks.append(
                RetrievedItem(
                    item_id=chunk_id,
                    item_type="chunk",
                    document_id=document_id,
                    chunk_id=chunk_id,
                    card_id=None,
                    text=seg.strip(),
                    metadata={
                        "via": "notebooklm",
                        "segment_index": idx,
                        "primary_source_id": primary_source_id,
                        "all_source_indices": seg_indices,
                    },
                    final_score=1.0 - idx * 0.05,  # 让前面段保持更高分
                )
            )

        return ParsedAnswer(
            answer_text=text,
            pseudo_chunks=pseudo_chunks,
            inline_citations=inline_citations,
        )

    # ------------------------------------------------------------------
    # 切分策略
    # ------------------------------------------------------------------
    @staticmethod
    def _split_by_paragraph(text: str) -> list[str]:
        return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]

    @staticmethod
    def _split_by_inline_citation(text: str) -> list[str]:
        # 在每个 ``[n]`` 标记之后切一刀,但保留标记本身在前一段
        pieces: list[str] = []
        last_end = 0
        for match in _CITATION_RE.finditer(text):
            end = match.end()
            piece = text[last_end:end].strip()
            if piece:
                pieces.append(piece)
            last_end = end
        tail = text[last_end:].strip()
        if tail:
            pieces.append(tail)
        return pieces or AnswerParser._split_by_paragraph(text)

    # ------------------------------------------------------------------
    # 引用解析
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_inline_citations(
        *,
        text: str,
        source_id_by_index: dict[int, str],
        document_id_by_source: dict[str, str],
    ) -> list[InlineCitation]:
        seen: set[int] = set()
        citations: list[InlineCitation] = []
        for match in _CITATION_RE.finditer(text):
            for raw in match.group(1).split(","):
                raw = raw.strip()
                if not raw.isdigit():
                    continue
                index = int(raw)
                if index in seen:
                    continue
                seen.add(index)
                source_id = source_id_by_index.get(index)
                document_id = document_id_by_source.get(source_id) if source_id else None
                citations.append(
                    InlineCitation(
                        index=index,
                        source_id=source_id,
                        document_id=document_id,
                        text_span=None,
                    )
                )
        return citations

    @staticmethod
    def _collect_indices(segment: str) -> list[int]:
        indices: list[int] = []
        for match in _BRACKET_GROUP_RE.finditer(segment):
            try:
                indices.append(int(match.group(1)))
            except ValueError:
                continue
        return indices

    @staticmethod
    def _build_chunk_id(notebook_id: str | None, source_id: str | None, segment_index: int) -> str:
        nb = (notebook_id or "NB").replace("-", "_")
        sid = (source_id or "anon").replace("-", "_")
        return f"NLM_{nb}_{sid}_{segment_index}"
