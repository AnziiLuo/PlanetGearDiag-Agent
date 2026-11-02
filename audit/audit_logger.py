"""阶段 1 的最小审计日志器（阶段 6 PR 6.4：从 ``governance/`` 改名到 ``audit/``）。

阶段 1 仅记录 ``event_type`` + ``payload`` + 可选 ``session_id``。已经覆盖规划文档
§16.2 列出的全部事件类型：

* ``asset_created`` / ``signal_uploaded`` / ``session_started``
* ``tool_call_started`` / ``tool_call_finished`` / ``evidence_created``
* ``blackboard_snapshot_created``

注意事项
--------
* **不要**在 payload 里写原始信号数组、API key 或 token；
* 大文件用 ``artifact_uri`` 引用，避免把对象存储路径展开成 base64；
* 阶段 7 的人工复核 / 阶段 8 的 evaluation 都会复用同一个 AuditLogger，所以
  字段命名统一使用 snake_case，便于后续做日志聚合。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from db.repositories.audit_repository import AuditRepository


class AuditLogger:
    """轻封装：把审计事件写入 ``audit_logs`` 表。"""

    def __init__(self, db: Session):
        self.repo = AuditRepository(db)

    def log(self, event_type: str, payload: dict[str, object], session_id: str | None = None) -> None:
        """记录一条事件。``session_id`` 可空，用于无会话上下文的事件（如 asset_created）。"""
        self.repo.create(event_type=event_type, payload=payload, session_id=session_id)
