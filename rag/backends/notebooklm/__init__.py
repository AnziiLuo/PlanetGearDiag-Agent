"""``rag/backends/notebooklm`` 子模块入口。

模块组织:
- ``client``           : subprocess 包装,直接调 ``npx notebooklm-client``;
- ``errors``           : 统一的异常体系;
- ``session_manager``  : 检查 / 维护 NotebookLM session;
- ``notebook_manager`` : 选 / 建 / 缓存当前生效的 notebook;
- ``source_mapper``    : document_id ↔ source_id 映射 + metadata 过滤;
- ``answer_parser``    : NotebookLM chat answer → pseudo-chunks;
- ``answer_cache``     : LRU + TTL,降低 NotebookLM 调用频率;
- ``notebooklm_backend``: 把以上组件按 ``RAGBackend`` 接口组装起来;
- ``factory``          : ``build_notebooklm_backend(db, rag_config)``,供 ``RAGFactory`` 注入。
"""
from rag.backends.notebooklm.client import NotebookLMClient
from rag.backends.notebooklm.errors import (
    NotebookLMError,
    NotebookLMNotEnabled,
    NotebookLMNotInstalled,
    NotebookLMRateLimited,
    NotebookLMSessionExpired,
    NotebookLMTimeout,
    NotebookLMUnknownResponse,
)
from rag.backends.notebooklm.factory import build_notebooklm_backend
from rag.backends.notebooklm.notebooklm_backend import NotebookLMRAGBackend

__all__ = [
    "NotebookLMClient",
    "NotebookLMRAGBackend",
    "build_notebooklm_backend",
    "NotebookLMError",
    "NotebookLMNotEnabled",
    "NotebookLMNotInstalled",
    "NotebookLMRateLimited",
    "NotebookLMSessionExpired",
    "NotebookLMTimeout",
    "NotebookLMUnknownResponse",
]
