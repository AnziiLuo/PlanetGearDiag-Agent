"""阶段六 b: NotebookLM 后端的错误体系。

立场:
- ``NotebookLMRAGBackend`` 内部凡是与外部 CLI / 网络相关的失败,都翻译成本模块的具体异常,
  让 ``RAGAgent`` 的 try/except 能识别"是否值得 fallback"或"是否要提示重新登录";
- 所有异常都派生自 ``RAGBackendError``,这样 ``isinstance(e, RAGBackendError)`` 一行
  即可判定 backend 失败,不与本地 backend 的异常混淆。
"""
from __future__ import annotations

from rag.backends.base import RAGBackendError


class NotebookLMError(RAGBackendError):
    """NotebookLM 相关的所有异常基类。"""


class NotebookLMNotInstalled(NotebookLMError):
    """``npx notebooklm`` 不可用(node 未装/包未装)。"""


class NotebookLMNotEnabled(NotebookLMError):
    """配置上未通过 consent + enabled=true 双重确认。

    阶段六 b 规划要求 NotebookLM 后端必须显式同意才能启用,以避免误把企业内部材料
    上传到 Google。该异常表示当前 backend.type=notebooklm 但 consent 未给出。
    """


class NotebookLMSessionExpired(NotebookLMError):
    """Session token 过期,需要重新 ``npx notebooklm export-session``。"""


class NotebookLMRateLimited(NotebookLMError):
    """触发 NotebookLM 的速率/配额限制。"""


class NotebookLMTimeout(NotebookLMError):
    """子进程或网络超时。"""


class NotebookLMUnknownResponse(NotebookLMError):
    """CLI 返回了无法解析的 JSON / 字段缺失。"""
