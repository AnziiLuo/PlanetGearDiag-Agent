from __future__ import annotations

import math
import re
from collections import Counter

from db.repositories.chunk_repository import ChunkRepository
from schemas.retrieval_schema import RetrievedItem


_TOKEN_RE = re.compile(r"[\w]+", re.UNICODE)


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text or "")]


class BM25Retriever:
    """阶段六:基于内存 BM25 的关键词检索器。

    立场(规划 13.4 节):
    - 阶段 6 chunk 数量较少,每次调用即时重建语料统计也够用;
    - 若后续 chunk 数过多,可换持久化 BM25 索引(参考 rank_bm25 / bm25s);
    - 与 VectorRetriever 在 HybridRetriever 中后融合(default vector_weight=0.65)。

    参数:
    - ``k1``: 词频饱和系数,默认 1.5;
    - ``b`` : 文档长度归一化系数,默认 0.75。
    """

    def __init__(self, chunk_repo: ChunkRepository, k1: float = 1.5, b: float = 0.75) -> None:
        self.chunk_repo = chunk_repo
        self.k1 = k1
        self.b = b

    def retrieve(
        self,
        query_text: str,
        top_k: int = 8,
        chunk_types: list[str] | None = None,
    ) -> list[RetrievedItem]:
        chunks = self.chunk_repo.list_filtered({"chunk_types": chunk_types}) if chunk_types else self.chunk_repo.list_all()
        if not chunks:
            return []
        query_terms = _tokenize(query_text)
        if not query_terms:
            return []

        tokenized: list[list[str]] = [_tokenize(c.text) for c in chunks]
        avg_len = sum(len(tokens) for tokens in tokenized) / max(len(tokenized), 1)
        df: Counter[str] = Counter()
        for tokens in tokenized:
            for term in set(tokens):
                df[term] += 1

        n_docs = len(tokenized)
        scored: list[tuple[float, int]] = []
        for idx, tokens in enumerate(tokenized):
            if not tokens:
                continue
            tf = Counter(tokens)
            score = 0.0
            for term in query_terms:
                if term not in tf:
                    continue
                idf = math.log((n_docs - df[term] + 0.5) / (df[term] + 0.5) + 1.0)
                numerator = tf[term] * (self.k1 + 1)
                denom = tf[term] + self.k1 * (1 - self.b + self.b * len(tokens) / max(avg_len, 1.0))
                score += idf * numerator / denom
            if score > 0:
                scored.append((score, idx))

        scored.sort(reverse=True)
        max_score = max((s for s, _ in scored), default=1.0)
        out: list[RetrievedItem] = []
        for score, idx in scored[:top_k]:
            chunk = chunks[idx]
            normalized = score / max_score if max_score > 0 else 0.0
            out.append(
                RetrievedItem(
                    item_id=chunk.chunk_id,
                    item_type="chunk",
                    document_id=chunk.document_id,
                    chunk_id=chunk.chunk_id,
                    text=chunk.text,
                    metadata={
                        "chunk_type": chunk.chunk_type,
                        "section_title": chunk.section_title,
                        **(chunk.metadata or {}),
                    },
                    bm25_score=normalized,
                    final_score=normalized,
                )
            )
        return out
