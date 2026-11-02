"""阶段 5 PR 5.1：``@audit`` 路由装饰器。

目的
----
现状（governance模块分析与修改.md §3.3 ①）：48 个 routes 中只有 7 个 stage 1-2
routes 调 ``AuditLogger(db).log(...)``。阶段 5+ 的 ~30 个业务 routes 完全没有
audit 记录。本装饰器为新 routes 提供"低成本接入" —— 不改函数体，只在
路由装饰器之后再加一层 ``@audit("event_name")`` 即可。

设计要点
--------
1. **失败吞异常**：审计是辅助设施，AuditLogger 写库失败 ≠ 业务请求失败。
   异常以 ``logger.warning`` 写本地日志，业务响应原样返回。
2. **轻量 payload**：默认 payload 只含 ``{"event": event_name}``。如需把请求中
   的 ID 字段（``session_id`` / ``agent_run_id`` / ``report_id`` / ``review_id``
   / ``human_gate_id`` / ``run_id``）写入 payload，传 ``payload_keys=[...]``。
3. **session_id 自动提取**：装饰器尝试从绑定后的参数（含 args 与 kwargs）中
   找 ``session_id``，作为 ``AuditLogger.log`` 的 ``session_id`` 参数；找不到则
   留空（不报错，因为 stage 1-2 已经允许 ``session_id=None``）。
4. **支持 args 与 kwargs**：FastAPI 通常按 keyword 注入参数，但测试 / 直接
   调用路径常用 positional。装饰器用 ``inspect.signature`` 把 args 映射回
   命名参数后再提取，两种风格皆可。
5. **不破坏 inline AuditLogger**：装饰器只用于阶段 5+ 当前没有 inline
   ``AuditLogger`` 调用的 routes，避免双写。已有 inline 的 7 个 routes 不装饰。
6. **从 kwargs / args 拿 db**：路由签名是 ``def fn(..., db: Session = Depends(db_dep))``，
   FastAPI 会以 keyword 传入；测试也通常 ``biz(db=db_session)``。装饰器从绑定后的
   参数取 ``db``，缺失则跳过 audit。

使用
----
.. code-block:: python

    @router.post("/start")
    @audit("session_started", payload_keys=["session_id"])
    def start_session(payload, db=Depends(db_dep)):
        ...

注意：``@audit`` 必须放在 ``@router.post(...)`` 之下、业务函数之上，否则
FastAPI 把装饰器后的 wrapper 注册成路由，参数注解会丢失（FastAPI 7+
通过 ``functools.wraps`` 透传可解决，本装饰器已带 ``@wraps``）。
"""
from __future__ import annotations

import inspect
import logging
from functools import wraps
from typing import Any, Callable, Iterable, TypeVar

from sqlalchemy.orm import Session

from audit.audit_logger import AuditLogger

_logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])

# 装饰器尝试自动提取的 session_id 候选字段：先 kwargs，再 payload.attr。
_SESSION_ID_KEYS = ("session_id",)
# 默认随 event 落库的可选字段（除了 session_id），按需补充。
_DEFAULT_PAYLOAD_KEYS: tuple[str, ...] = ()


def _coerce_str(value: object) -> str | None:
    """把候选 session_id 安全转成 str；None / 非字符串可识别值 → None。"""
    if value is None:
        return None
    if isinstance(value, str):
        return value or None
    # 一些 schema response 可能用 pydantic model；尝试取属性
    return None


def _bind_arguments(
    func: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]
) -> dict[str, Any]:
    """把 args + kwargs 按函数签名映射成 ``{name: value}`` dict。

    用 ``inspect.signature(...).bind_partial`` 而非 ``bind`` —— 装饰器场景
    可能没有提供全部参数（如 FastAPI 在 Depends 注入前装饰器层次还看不到 db），
    用 partial 不会因缺参报错。
    """
    try:
        sig = inspect.signature(func)
        bound = sig.bind_partial(*args, **kwargs)
        return dict(bound.arguments)
    except (TypeError, ValueError):
        # 签名解析失败：退化为只用 kwargs（与历史 _extract_* 行为兼容）
        return dict(kwargs)


def _extract_session_id(named: dict[str, Any]) -> str | None:
    """从绑定后的命名参数中提取 session_id。

    优先级：``named[session_id]`` > ``named[payload].session_id``。
    """
    for key in _SESSION_ID_KEYS:
        if key in named:
            sid = _coerce_str(named[key])
            if sid:
                return sid
    payload = named.get("payload")
    if payload is not None:
        for key in _SESSION_ID_KEYS:
            sid = _coerce_str(getattr(payload, key, None))
            if sid:
                return sid
    return None


def _extract_payload(named: dict[str, Any], payload_keys: Iterable[str]) -> dict[str, Any]:
    """按 payload_keys 从绑定后的命名参数 / payload 模型中取字段。"""
    out: dict[str, Any] = {}
    payload_obj = named.get("payload")
    for key in payload_keys:
        if key in named and named[key] is not None:
            out[key] = named[key]
        elif payload_obj is not None:
            value = getattr(payload_obj, key, None)
            if value is not None:
                out[key] = value
    return out


def audit(
    event_name: str,
    *,
    payload_keys: Iterable[str] | None = None,
) -> Callable[[F], F]:
    """Route 装饰器：业务成功后写一条 ``audit_logs``。

    Parameters
    ----------
    event_name
        AuditLogger 事件类型（snake_case），如 ``"agent_run_created"`` /
        ``"report_generated"``。
    payload_keys
        额外写入 ``audit_logs.payload`` 的字段名列表。装饰器会按顺序从命名参数
        与 ``payload`` 模型中查找这些字段。若该字段值为 ``None`` 则跳过。
        默认 ``None`` → 仅记录 ``{"event": event_name}``。
    """
    keys: tuple[str, ...] = tuple(payload_keys) if payload_keys else _DEFAULT_PAYLOAD_KEYS

    def _decorator(func: F) -> F:
        @wraps(func)
        def _wrapper(*args: Any, **kwargs: Any) -> Any:
            # 业务成功后再 audit；业务异常直接抛出（不写 audit）
            result = func(*args, **kwargs)
            named = _bind_arguments(func, args, kwargs)
            db = named.get("db")
            if not isinstance(db, Session):
                # 装饰器只在 FastAPI 路由场景下生效；非路由调用路径直接跳过 audit
                return result
            session_id = _extract_session_id(named)
            extras = _extract_payload(named, keys)
            payload: dict[str, Any] = {"event": event_name}
            if session_id is not None:
                payload["session_id"] = session_id
            payload.update(extras)
            try:
                AuditLogger(db).log(event_name, payload=payload, session_id=session_id)
            except Exception as exc:  # noqa: BLE001 — audit 不能让业务 500
                _logger.warning(
                    "audit logger failed for event=%s session_id=%s error=%s",
                    event_name,
                    session_id,
                    exc,
                )
            return result

        return _wrapper  # type: ignore[return-value]

    return _decorator


__all__ = ["audit"]
