"""阶段六 b: ``RAGBackend`` 装配工厂。

立场:
- 把 backend 选择逻辑集中在这里,``rag.factory.RAGFactory`` 只调用一次 ``build_backend``;
- 阶段六 b 支持 ``local`` / ``notebooklm`` 二选一 (规划用户决策: 不做 hybrid);
- 不识别的 backend 类型会抛 ``ValueError``,避免静默走错路径。

如何读取 backend 选择:
- 优先从传入的 ``rag_config`` 字典 (来自 ``configs/rag.yaml``) 中的 ``backend.type`` 读取;
- 缺省字段 → ``local``。
"""
from __future__ import annotations

from typing import Any, Callable

from sqlalchemy.orm import Session

from rag.backends.base import RAGBackend
from rag.backends.local_backend import LocalRAGBackend


def _resolve_backend_type(rag_config: dict[str, Any] | None) -> str:
    """从 rag.yaml 的 dict 读出 backend.type,缺省 'local'。"""
    rag_config = rag_config or {}
    rag_block = rag_config.get("rag") or rag_config
    backend_block = rag_block.get("backend") or {}
    return backend_block.get("type") or "local"


def build_backend(
    *,
    db: Session,
    rag_config: dict[str, Any] | None,
    ingest_pipeline,
    retrieval_pipeline,
    document_repo,
    notebooklm_factory: Callable | None = None,
) -> RAGBackend:
    """根据 rag.yaml 的 backend.type 选择具体 RAGBackend。

    参数:
    - ``db``                   : 当前请求绑定的 SQLAlchemy Session;
    - ``rag_config``           : ``configs/rag.yaml`` 解析出的 dict;
    - ``ingest_pipeline``      : 已组装的 ``IngestPipeline``(本地后端使用);
    - ``retrieval_pipeline``   : 已组装的 ``RetrievalPipeline``(本地后端使用);
    - ``document_repo``        : DocumentRepository(两个后端都需要);
    - ``notebooklm_factory``   : *可选* 的 NotebookLM 后端构造器。为 ``None`` 时
      会尝试 import ``rag.backends.notebooklm.build_notebooklm_backend``,
      让 ``backend.type=notebooklm`` 也能开箱即用。
    """
    backend_type = _resolve_backend_type(rag_config)

    if backend_type == "local":
        return LocalRAGBackend(
            ingest_pipeline=ingest_pipeline,
            retrieval_pipeline=retrieval_pipeline,
            document_repo=document_repo,
        )
    if backend_type == "notebooklm":
        builder = notebooklm_factory
        if builder is None:
            from rag.backends.notebooklm.factory import build_notebooklm_backend as _default_builder
            builder = _default_builder
        return builder(db=db, rag_config=rag_config)
    raise ValueError(
        f"未知的 rag.backend.type: {backend_type!r}; 仅支持 'local' / 'notebooklm'。"
    )
