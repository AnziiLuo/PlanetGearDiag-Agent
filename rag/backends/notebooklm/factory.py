"""阶段六 b: 构造 ``NotebookLMRAGBackend`` 的工厂函数。

立场:
- ``RAGFactory`` 在初始化期会调用 ``build_notebooklm_backend(db, rag_config)``,
  本函数负责把仓储、客户端、协作器一次性装配好;
- consent 检查在这里做,失败立即抛 ``NotebookLMNotEnabled``,
  让 ``RAGFactory`` 直接报错而不是退化到 local(Step 1 决策: 不做 hybrid)。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from core.config import load_notebooklm_config
from db.repositories.document_repository import DocumentRepository
from db.repositories.notebooklm_chat_repository import NotebookLMChatRepository
from db.repositories.notebooklm_notebook_repository import NotebookLMNotebookRepository
from db.repositories.notebooklm_source_repository import NotebookLMSourceRepository
from db.repositories.retrieval_query_repository import RetrievalQueryRepository
from db.repositories.retrieval_result_repository import RetrievalResultRepository
from rag.backends.notebooklm.answer_cache import AnswerCache
from rag.backends.notebooklm.answer_parser import AnswerParser
from rag.backends.notebooklm.client import NotebookLMClient, NotebookLMClientConfig
from rag.backends.notebooklm.notebook_manager import NotebookManager
from rag.backends.notebooklm.notebooklm_backend import (
    NotebookLMRAGBackend,
    _ensure_consent,
)
from rag.backends.notebooklm.session_manager import SessionManager
from rag.backends.notebooklm.source_mapper import SourceMapper


def build_notebooklm_backend(
    *,
    db: Session,
    rag_config: dict[str, Any] | None = None,
    notebooklm_config: dict[str, Any] | None = None,
    client: NotebookLMClient | None = None,
) -> NotebookLMRAGBackend:
    """装配 NotebookLM RAG 后端。

    参数:
    - ``db``                 : 当前请求的 SQLAlchemy Session;
    - ``rag_config``         : ``configs/rag.yaml`` 解析出的 dict (可缺省);
    - ``notebooklm_config``  : ``configs/notebooklm.yaml`` 解析出的 dict;
      为 ``None`` 时调 ``load_notebooklm_config()``;
    - ``client``             : 可选,供测试注入 fake client;为 ``None`` 时按 yaml 构造。
    """
    nlm_config = notebooklm_config if notebooklm_config is not None else load_notebooklm_config()
    _ensure_consent(nlm_config)

    nlm_section = nlm_config.get("notebooklm") or nlm_config
    cli_cfg = NotebookLMClientConfig.from_dict(nlm_section.get("cli") or {})
    client = client or NotebookLMClient(cli_cfg)

    notebook_repo = NotebookLMNotebookRepository(db)
    source_repo = NotebookLMSourceRepository(db)
    chat_repo = NotebookLMChatRepository(db)
    document_repo = DocumentRepository(db)

    notebook_manager = NotebookManager(
        client=client,
        repo=notebook_repo,
        config=nlm_section.get("notebook_strategy") or {},
    )
    source_mapper = SourceMapper(document_repo=document_repo, source_repo=source_repo)
    retrieval_cfg = nlm_section.get("retrieval") or {}
    answer_parser = AnswerParser(
        strategy=str(retrieval_cfg.get("answer_segment_strategy", "by_paragraph")),
        max_pseudo_chunks=int(retrieval_cfg.get("max_pseudo_chunks_per_answer", 8)),
    )
    cache_cfg = nlm_section.get("cache") or {}
    answer_cache = AnswerCache(
        max_entries=int(cache_cfg.get("max_entries", 1000)),
        ttl_seconds=int(cache_cfg.get("ttl_hours", 24)) * 3600,
    )
    session_manager = SessionManager(client)

    return NotebookLMRAGBackend(
        client=client,
        notebook_manager=notebook_manager,
        source_mapper=source_mapper,
        answer_parser=answer_parser,
        answer_cache=answer_cache,
        session_manager=session_manager,
        document_repo=document_repo,
        notebook_repo=notebook_repo,
        source_repo=source_repo,
        chat_repo=chat_repo,
        query_repo=RetrievalQueryRepository(db),
        result_repo=RetrievalResultRepository(db),
        granularity_warning=bool(retrieval_cfg.get("granularity_warning", True)),
    )
