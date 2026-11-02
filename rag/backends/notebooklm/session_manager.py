"""阶段六 b: NotebookLM session 状态管理。

立场:
- 阶段 6 b 不在系统内自动跑 ``npx notebooklm export-session``,因为该命令需要交互式
  浏览器登录,无法在服务端无人值守完成;
- 本模块只负责"探活":通过 ``client.diagnose()`` 判断当前 session 是否可用,
  把结果汇报给 health(),失败时让用户在 UI 触发重新登录。
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from rag.backends.notebooklm.client import NotebookLMClient
from rag.backends.notebooklm.errors import (
    NotebookLMError,
    NotebookLMNotInstalled,
    NotebookLMSessionExpired,
)


@dataclass
class SessionStatus:
    """Session 探活结果(供 UI / health() 渲染)。"""

    ok: bool
    reason: str = ""
    transport: str = ""
    last_check_ts: float = 0.0
    raw: dict[str, Any] | None = None


class SessionManager:
    """对 NotebookLMClient 的 session 状态做带 TTL 的缓存。"""

    def __init__(self, client: NotebookLMClient, *, ttl_seconds: int = 60) -> None:
        self.client = client
        self.ttl_seconds = ttl_seconds
        self._cache: SessionStatus | None = None

    def status(self, *, force: bool = False) -> SessionStatus:
        """返回最近一次探活结果;若过期或 ``force=True`` 则重新探。"""
        now = time.time()
        if (
            not force
            and self._cache is not None
            and (now - self._cache.last_check_ts) < self.ttl_seconds
        ):
            return self._cache
        self._cache = self._probe()
        return self._cache

    def invalidate(self) -> None:
        """强制下次 ``status()`` 重新探活(用户在 UI 重新登录后调一次)。"""
        self._cache = None

    # ------------------------------------------------------------------
    def _probe(self) -> SessionStatus:
        try:
            payload = self.client.diagnose()
        except NotebookLMNotInstalled as exc:
            return SessionStatus(ok=False, reason=f"not_installed: {exc}", last_check_ts=time.time())
        except NotebookLMSessionExpired as exc:
            return SessionStatus(ok=False, reason=f"session_expired: {exc}", last_check_ts=time.time())
        except NotebookLMError as exc:
            return SessionStatus(ok=False, reason=str(exc), last_check_ts=time.time())

        ok = bool(payload) and not payload.get("error") and payload.get("ok", True) is not False
        # ``diagnose`` 里通常会带 transport 字段
        transport = ""
        if isinstance(payload, dict):
            transport = str(payload.get("transport") or payload.get("transportMode") or "")
        return SessionStatus(
            ok=ok,
            reason="" if ok else (payload.get("error") if isinstance(payload, dict) else "unknown_error"),
            transport=transport,
            last_check_ts=time.time(),
            raw=payload if isinstance(payload, dict) else None,
        )
