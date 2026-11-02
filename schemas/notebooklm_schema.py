"""阶段六 b: NotebookLM 后端的数据 schema。

NotebookLM 把检索 / chat 全部黑盒化,我们这边需要保留三类元数据:
1. ``NotebookLMNotebook``  : 我们用过的 NotebookLM notebook 句柄;
2. ``NotebookLMSource``    : 该 notebook 中的 source(NotebookLM 视角)与
   我们 ``documents.document_id`` 的双向映射;
3. ``NotebookLMChat``      : 每次 chat 的请求 + 答案,用于审计 / 重放 / 评测。

注意事项:
- 这些 schema 只用于 NotebookLM 后端,本地后端不会触碰;
- ``inline_citations`` / ``pseudo_chunk_ids`` 都是数组,具体格式由 ``AnswerParser``
  在 Step 4 实施时定义,本 schema 只保证字段存在;
- ``ttl_expires_at`` 字段供 NotebookManager 在 per_session 模式下做自动清理。
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


SourceKind = Literal["file", "url", "text"]
NotebookMode = Literal["shared", "per_session"]


class NotebookLMNotebook(BaseModel):
    """一份 NotebookLM 笔记本。"""

    notebook_id: str                     # NotebookLM 自家 ID
    name: str                            # 给人看的名字
    mode: NotebookMode = "shared"        # 共享 / 每 session 独立
    session_id: str | None = None        # per_session 模式下的关联 session
    source_count: int = 0                # 同步状态用的快照
    created_at: datetime
    updated_at: datetime | None = None
    ttl_expires_at: datetime | None = None  # per_session 模式可设置过期清理时间


class NotebookLMSource(BaseModel):
    """NotebookLM 中一条 source(论文 / URL / 文本片段) 的本地映射。"""

    source_id: str                       # NotebookLM 自家 source id
    notebook_id: str                     # 所属 notebook_id
    document_id: str                     # 我们 documents 表的主键(双向映射)

    source_kind: SourceKind
    original_uri: str | None = None      # 文件路径 / URL / 内联文本前 N 字
    title: str | None = None
    summary: str | None = None           # NotebookLM ``getSourceSummary`` 缓存
    upload_status: Literal["pending", "uploaded", "failed"] = "pending"
    error_message: str | None = None     # 失败原因(便于 UI 展示)

    created_at: datetime
    updated_at: datetime | None = None


class InlineCitation(BaseModel):
    """NotebookLM chat answer 中的 inline 引用标记(如 ``[1]``)。"""

    index: int                           # 标记编号
    source_id: str | None = None         # 映射回 NotebookLM source_id
    document_id: str | None = None       # 进一步映射回我们自己的 document_id
    text_span: str | None = None         # 命中片段(NotebookLM 若返回)


class NotebookLMChat(BaseModel):
    """单次 NotebookLM chat 调用的审计记录。"""

    chat_id: str                         # 我们自己生成,便于跨表关联
    thread_id: str | None = None         # NotebookLM 给的 threadId(可能缺失)
    notebook_id: str

    session_id: str | None = None        # 关联诊断 session
    agent_run_id: str | None = None
    agent_step_id: str | None = None

    purpose: str                         # 与 RetrievalQuery.purpose 对齐
    query_text: str
    queried_source_ids: list[str] = Field(default_factory=list)  # 本次提交给 NotebookLM 的 source_ids

    answer_text: str = ""                # NotebookLM 原始回答
    inline_citations: list[InlineCitation] = Field(default_factory=list)
    pseudo_chunk_ids: list[str] = Field(default_factory=list)  # AnswerParser 切出的伪 chunk ID

    cache_hit: bool = False              # 是否命中 AnswerCache
    error: str | None = None             # 调用失败时填写

    created_at: datetime
