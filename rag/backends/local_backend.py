"""阶段六 b: 本地 hybrid 检索后端。

立场:
- 100% 复用阶段六 a 已有的 ``IngestPipeline`` 与 ``RetrievalPipeline``,
  只是套上 ``RAGBackend`` 接口的外壳;
- 不引入任何新行为,保证 ``backend.type=local`` 与 *没有 backend 抽象时* 完全一致;
- 实现里的 ``run`` 直接转发到 ``retrieval_pipeline.run``,鸭子兼容。

依赖:
- ``ingest_pipeline``    : 由 ``RAGFactory`` 装配好的 ``IngestPipeline``;
- ``retrieval_pipeline`` : 由 ``RAGFactory`` 装配好的 ``RetrievalPipeline``;
- ``document_repo``      : 删除文档时同步清理 documents 表。
"""
from __future__ import annotations

from pathlib import Path

from rag.backends.base import RAGBackend
from rag.pipelines.ingest_pipeline import IngestPipeline, IngestResult
from rag.retrieval.retrieval_pipeline import RetrievalPipeline
from schemas.retrieval_schema import RetrievalResult


class LocalRAGBackend(RAGBackend):
    """本地 hybrid 检索后端(包装现有 pipeline)。"""

    backend_name = "local"

    def __init__(
        self,
        *,
        ingest_pipeline: IngestPipeline,
        retrieval_pipeline: RetrievalPipeline,
        document_repo,
    ) -> None:
        self.ingest_pipeline = ingest_pipeline
        self.retrieval_pipeline = retrieval_pipeline
        self.document_repo = document_repo

    # ------------------------------------------------------------------
    # ingest
    # ------------------------------------------------------------------
    def ingest_file(
        self,
        *,
        file_path: Path,
        raw_metadata: dict | None = None,
        document_type: str | None = None,
    ) -> IngestResult:
        # ``IngestPipeline.run`` 会从文件后缀推断 document_type;若调用方明确传了 document_type,
        # 优先把它写到 raw_metadata 让 metadata_normalizer 接管。
        meta = dict(raw_metadata or {})
        if document_type and "document_type" not in meta:
            meta["document_type"] = document_type
        result = self.ingest_pipeline.run(file_path, raw_metadata=meta)
        result.backend_name = self.backend_name
        return result

    def ingest_text(
        self,
        *,
        filename: str,
        text: str,
        raw_metadata: dict | None = None,
        document_type: str | None = None,
    ) -> IngestResult:
        result = self.ingest_pipeline.run_text(
            filename=filename,
            text=text,
            raw_metadata=raw_metadata,
            document_type=document_type or "unknown",
        )
        result.backend_name = self.backend_name
        return result

    # ------------------------------------------------------------------
    # retrieve
    # ------------------------------------------------------------------
    def run(
        self,
        *,
        purpose: str,
        query_text: str,
        session_context: dict | None = None,
        top_k: int = 8,
        session_id: str | None = None,
        agent_run_id: str | None = None,
        agent_step_id: str | None = None,
    ) -> RetrievalResult:
        return self.retrieval_pipeline.run(
            purpose=purpose,
            query_text=query_text,
            session_context=session_context,
            top_k=top_k,
            session_id=session_id,
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
        )

    # ------------------------------------------------------------------
    # 维护
    # ------------------------------------------------------------------
    def delete_document(self, document_id: str) -> bool:
        if self.document_repo is None:
            return False
        return self.document_repo.delete(document_id)

    def health(self) -> dict:
        # 本地后端没有外部依赖,默认 ok=True,details 仅汇报当前 retrieval 配置。
        return {
            "ok": True,
            "backend": self.backend_name,
            "details": {
                "vector_weight": getattr(self.retrieval_pipeline.hybrid, "vector_weight", None),
                "bm25_weight": getattr(self.retrieval_pipeline.hybrid, "bm25_weight", None),
            },
            "warnings": [],
        }
