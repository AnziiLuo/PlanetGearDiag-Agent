"""阶段六 b: RAG 后端抽象基类。

一个 ``RAGBackend`` 必须能完成:
1. **接入** 一份外部文档(文件/文本) → 落地为 ``DocumentRecord`` 与必要的下游产物;
2. **检索** 给定 query/purpose/上下文 → 返回 ``RetrievalResult`` (一组 ``RetrievedItem``);
3. **删除** 已接入文档(本地与远端 source 同步);
4. **健康检查** 返回当前后端可用性,便于 UI 展示徽章。

与现有 ``RetrievalPipeline.run`` 签名保持一致(见 ``run`` 方法)的设计,
让 ``RAGAnswerPipeline`` 可以把 backend 当作 retrieval_pipeline 传入,
``ClaimBuilder`` / ``ApplicabilityChecker`` 等下游链路一行不动。

注意事项:
- backend 实现失败时,应当抛出 ``RAGBackendError`` 子类,而不是 silently 返回空结果;
  ``RAGAgent`` 已有 try/except 包裹会保证主诊断流程不中断,但 backend 自身
  必须把失败信息暴露给上层(写 ``RetrievalResult.warnings`` 或抛异常皆可);
- backend 不负责 claim 构造与 grounding,这些由 ``rag.grounding`` 完成;
- 不同 backend 可以共用同一份 ``rag_claims`` / ``citations`` / ``claim_verifications``
  落库逻辑,只是检索粒度与 source 概念不同。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from rag.pipelines.ingest_pipeline import IngestResult
from schemas.retrieval_schema import RetrievalResult


class RAGBackendError(Exception):
    """所有 RAGBackend 实现可能抛出的基类异常。"""


class RAGBackend(ABC):
    """RAG 后端抽象基类。

    所有后端实例应是无状态或仅持有可重入的依赖(repo / client),
    构造期不会发起网络请求,以保证 ``RAGFactory`` 创建廉价。
    """

    backend_name: str = "abstract"

    # ------------------------------------------------------------------
    # ingest
    # ------------------------------------------------------------------
    @abstractmethod
    def ingest_file(
        self,
        *,
        file_path: Path,
        raw_metadata: dict | None = None,
        document_type: str | None = None,
    ) -> IngestResult:
        """把本地文件接入 RAG。

        参数:
        - ``file_path``    : 文件绝对路径,backend 自行决定是上传还是本地处理;
        - ``raw_metadata`` : 同 ``DocumentMetadata`` 的字段,backend 必须保留并写入
          ``documents`` 表,以便 metadata 过滤;
        - ``document_type``: paper / case_record / manual ...,与现有 schema 对齐。
        """

    @abstractmethod
    def ingest_text(
        self,
        *,
        filename: str,
        text: str,
        raw_metadata: dict | None = None,
        document_type: str | None = None,
    ) -> IngestResult:
        """把内联文本接入 RAG(用于复制粘贴 / Markdown 调试)。"""

    # ------------------------------------------------------------------
    # retrieve
    # ------------------------------------------------------------------
    @abstractmethod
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
        """检索入口。签名与 ``RetrievalPipeline.run`` 完全一致。

        - ``session_context`` 至少包含 ``asset_type / quality_state / focused_fault_type``
          等字段,backend 应据此做 metadata 过滤(本地是软过滤,NotebookLM 是硬过滤,
          因为 NotebookLM 不感知 metadata);
        - 检索结果必须是 ``RetrievalResult`` 实例,``warnings`` 用于披露 backend 特定提示
          (如 ``granularity=source`` / ``cache_hit`` / ``rate_limited``)。
        """

    # ------------------------------------------------------------------
    # 维护
    # ------------------------------------------------------------------
    @abstractmethod
    def delete_document(self, document_id: str) -> bool:
        """删除文档及其在 backend 侧的所有附属物(chunks/sources/embeddings)。"""

    @abstractmethod
    def health(self) -> dict:
        """健康检查。

        返回结构:
        ```
        {
            "ok": bool,
            "backend": str,        # backend_name
            "details": dict,       # backend-specific
            "warnings": list[str],
        }
        ```
        """
