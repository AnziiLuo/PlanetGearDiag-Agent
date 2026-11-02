"""阶段 5 PR 5.1：``@audit`` 装饰器单元测试。

覆盖：
- 业务成功后调 AuditLogger.log；
- AuditLogger 写库失败时不抛、原样返回；
- payload_keys 把 kwargs / payload 字段写入 audit payload；
- ``session_id`` 从 kwargs 与 payload 自动提取。
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.orm import Session

from app._audit_decorator import audit


class _FakePayload:
    """模拟 FastAPI body model（pydantic BaseModel-like 接口）。"""

    def __init__(self, session_id: str | None = None, agent_run_id: str | None = None) -> None:
        self.session_id = session_id
        self.agent_run_id = agent_run_id


def test_audit_writes_event_on_success(db_session: Session) -> None:
    """业务函数成功 → AuditLogger.log 被调用。"""
    with patch("app._audit_decorator.AuditLogger") as MockLogger:
        instance = MagicMock()
        MockLogger.return_value = instance

        @audit("test_event")
        def biz(*, db: Session) -> str:
            return "ok"

        result = biz(db=db_session)
        assert result == "ok"
        instance.log.assert_called_once()
        args, kwargs = instance.log.call_args
        assert args[0] == "test_event"
        assert kwargs["payload"]["event"] == "test_event"


def test_audit_swallows_logger_exception(db_session: Session, caplog) -> None:
    """AuditLogger 抛异常时装饰器吞掉 + warning，不影响业务返回。"""
    with patch("app._audit_decorator.AuditLogger") as MockLogger:
        instance = MagicMock()
        instance.log.side_effect = RuntimeError("db down")
        MockLogger.return_value = instance

        @audit("test_event")
        def biz(*, db: Session) -> str:
            return "ok"

        with caplog.at_level("WARNING"):
            result = biz(db=db_session)
        assert result == "ok"
        assert any("audit logger failed" in r.message for r in caplog.records)


def test_audit_extracts_payload_keys_from_kwargs(db_session: Session) -> None:
    """``payload_keys=["agent_run_id"]`` 把 kwargs 中该字段写入 payload。"""
    with patch("app._audit_decorator.AuditLogger") as MockLogger:
        instance = MagicMock()
        MockLogger.return_value = instance

        @audit("test_event", payload_keys=["agent_run_id"])
        def biz(agent_run_id: str, *, db: Session) -> str:
            return agent_run_id

        biz("AGR_1", db=db_session)
        kwargs = instance.log.call_args.kwargs
        assert kwargs["payload"]["agent_run_id"] == "AGR_1"


def test_audit_extracts_session_id_from_payload(db_session: Session) -> None:
    """payload 模型上的 ``session_id`` 自动作为 AuditLogger.log 的 session_id 参数。"""
    with patch("app._audit_decorator.AuditLogger") as MockLogger:
        instance = MagicMock()
        MockLogger.return_value = instance

        @audit("test_event")
        def biz(payload: _FakePayload, *, db: Session) -> str:
            return "ok"

        biz(_FakePayload(session_id="DS_42"), db=db_session)
        kwargs = instance.log.call_args.kwargs
        assert kwargs["session_id"] == "DS_42"
        assert kwargs["payload"]["session_id"] == "DS_42"


def test_audit_no_db_kwarg_skips(db_session: Session) -> None:
    """``db`` 不在 kwargs 时（非路由调用路径）跳过 audit 不报错。"""
    with patch("app._audit_decorator.AuditLogger") as MockLogger:

        @audit("test_event")
        def biz() -> str:
            return "ok"

        result = biz()
        assert result == "ok"
        MockLogger.assert_not_called()


def test_audit_propagates_business_exception(db_session: Session) -> None:
    """业务函数抛异常 → 装饰器不捕获、不写 audit。"""
    with patch("app._audit_decorator.AuditLogger") as MockLogger:

        @audit("test_event")
        def biz(*, db: Session) -> str:
            raise ValueError("boom")

        with pytest.raises(ValueError, match="boom"):
            biz(db=db_session)
        MockLogger.assert_not_called()
