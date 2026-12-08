"""PoC ReAct controller 的 REST 路由 (``/api/agentic-runs``).

与 ``/api/agent-runs`` (13 步 pipeline) 完全独立, 共用 ``agent_runs`` 物理表
但用 ``run_mode='agentic_poc'`` 区分. 端点设计有意精简, 不复制 13 步的
``step / pause / resume / human-gates`` —— PoC ReAct 滚动窗口语义不允许人为单步,
不接 human gate.

端点列表:
- POST ``/api/agentic-runs``                 创建 (status=created)
- POST ``/api/agentic-runs/{id}/start``      启动 background thread, 立即返回
- POST ``/api/agentic-runs/{id}/stop``       cooperative cancel
- GET  ``/api/agentic-runs/{id}``            run record (含 status / current_step_index)
- GET  ``/api/agentic-runs/{id}/messages``   ``agent_messages`` 全表 (前端轮询用)
- GET  ``/api/agentic-runs/{id}/summary``    skills_called / rag_questions / finalized
- GET  ``/api/agentic-runs/{id}/events``     SSE 实时流 (前端 EventSource 订阅用)

3 个 POST 全部 ``@audit``, GET 不打 audit (照抄 ``routes_agent_runs.py`` 模式).
"""
from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from agents.agentic_runtime import AgenticRuntime, subscribe
from app._audit_decorator import audit
from app.dependencies import db_dep, registry_dep, store_dep
from data.storage.local_store import LocalObjectStore
from schemas.agent_schema import AgentRunRecord
from schemas.agentic_schema import (
    AgenticMessagesResponse,
    AgenticRunCreateRequest,
    AgenticRunSummary,
)
from skills.registry import SkillRegistry

_LOG = logging.getLogger(__name__)

router = APIRouter(prefix="/api/agentic-runs", tags=["agentic-runs"])


def _runtime(
    db: Session, registry: SkillRegistry, store: LocalObjectStore
) -> AgenticRuntime:
    """每次 request 重建 runtime, 避免跨请求共享 db session."""
    return AgenticRuntime(db=db, registry=registry, object_store=store)


# ----------------------------------------------------------------------
# POST endpoints (写 + audit)
# ----------------------------------------------------------------------
@router.post("", response_model=AgentRunRecord)
@audit("agentic_run_created", payload_keys=["session_id"])
def create_agentic_run(
    payload: AgenticRunCreateRequest,
    db: Session = Depends(db_dep),
    registry: SkillRegistry = Depends(registry_dep),
    store: LocalObjectStore = Depends(store_dep),
) -> AgentRunRecord:
    try:
        return _runtime(db, registry, store).create_run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{agent_run_id}/start", response_model=AgentRunRecord)
@audit("agentic_run_started", payload_keys=["agent_run_id"])
def start_agentic_run(
    agent_run_id: str,
    db: Session = Depends(db_dep),
    registry: SkillRegistry = Depends(registry_dep),
    store: LocalObjectStore = Depends(store_dep),
) -> AgentRunRecord:
    try:
        return _runtime(db, registry, store).start_async(agent_run_id)
    except ValueError as exc:
        # ValueError 区分 not found vs invalid status, 都映射 400 (start 不返 404
        # 比较好 — 客户端拿到的是"操作不被允许"语义).
        msg = str(exc)
        status_code = 404 if "not found" in msg else 400
        raise HTTPException(status_code=status_code, detail=msg) from exc


@router.post("/{agent_run_id}/stop", response_model=AgentRunRecord)
@audit("agentic_run_stopped", payload_keys=["agent_run_id"])
def stop_agentic_run(
    agent_run_id: str,
    db: Session = Depends(db_dep),
    registry: SkillRegistry = Depends(registry_dep),
    store: LocalObjectStore = Depends(store_dep),
) -> AgentRunRecord:
    try:
        return _runtime(db, registry, store).stop(agent_run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ----------------------------------------------------------------------
# GET endpoints (只读, 无 audit)
# ----------------------------------------------------------------------
@router.get("/{agent_run_id}", response_model=AgentRunRecord)
def get_agentic_run(
    agent_run_id: str,
    db: Session = Depends(db_dep),
    registry: SkillRegistry = Depends(registry_dep),
    store: LocalObjectStore = Depends(store_dep),
) -> AgentRunRecord:
    try:
        return _runtime(db, registry, store).get_run(agent_run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{agent_run_id}/messages", response_model=AgenticMessagesResponse)
def list_agentic_run_messages(
    agent_run_id: str,
    db: Session = Depends(db_dep),
    registry: SkillRegistry = Depends(registry_dep),
    store: LocalObjectStore = Depends(store_dep),
) -> AgenticMessagesResponse:
    runtime = _runtime(db, registry, store)
    # get_run 仅用于 404 校验; 命中即继续
    try:
        runtime.get_run(agent_run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return AgenticMessagesResponse(messages=runtime.list_messages(agent_run_id))


@router.get("/{agent_run_id}/summary", response_model=AgenticRunSummary)
def get_agentic_run_summary(
    agent_run_id: str,
    db: Session = Depends(db_dep),
    registry: SkillRegistry = Depends(registry_dep),
    store: LocalObjectStore = Depends(store_dep),
) -> AgenticRunSummary:
    try:
        return _runtime(db, registry, store).get_summary(agent_run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ====================================================================
# SSE 流端点 — 前端 EventSource 订阅
#
# 设计原则:
# 1. 进流时先 dump 现有 agent_messages (避免前端打开时错过早期 step)
# 2. 之后订阅 _SSE_QUEUES 拿 future events (controller _record_step 末尾 publish)
# 3. ping=15s 心跳保活 (LLM 单步可能耗时 30-60s, 中间无新消息浏览器以为断连)
# 4. 客户端断连或 run 完成时退出 generator, subscribe 内 finally 清 queue
# ====================================================================
@router.get("/{agent_run_id}/events")
async def stream_agentic_run_events(
    agent_run_id: str,
    db: Session = Depends(db_dep),
    registry: SkillRegistry = Depends(registry_dep),
    store: LocalObjectStore = Depends(store_dep),
):
    """SSE 流, 实时推 agent_messages.

    前端 ``new EventSource('/api/agentic-runs/AGR_xxx/events')`` 接入.

    事件格式 (SSE ``data:`` 字段是 JSON 字符串):
        {
            "agent_message_id": "AMS_...",
            "agent_run_id": "AGR_...",
            "step_index": 3,
            "role": "agent",
            "message_type": "react_call_skill",
            "content": "{\"thought\":..., \"action\":..., ...}",  # 已序列化的 JSON 字符串
            "created_at": "2026-05-16T..."
        }
    """
    runtime = _runtime(db, registry, store)
    # 1) 404 校验
    try:
        run = runtime.get_run(agent_run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    # 2) 先 snapshot 现有 messages (浏览器开流时已经跑过的 step 也能看到)
    existing_messages = runtime.list_messages(agent_run_id)
    initial_status = run.status

    async def event_generator():
        # 2a) 把已有 messages 一个个 yield 给前端
        for msg in existing_messages:
            yield {
                "event": "message",
                "data": json.dumps(msg, ensure_ascii=False, default=str),
            }
        # 2b) 如果 run 已经完成, 不再订阅 — 直接 yield 一个 done 事件然后退
        if initial_status in {"completed", "stopped"}:
            yield {
                "event": "done",
                "data": json.dumps(
                    {"status": initial_status, "agent_run_id": agent_run_id}
                ),
            }
            return
        # 3) 订阅 future events
        async for payload in subscribe(agent_run_id):
            # 3a) Terminal sentinel — _run_in_thread 收尾时推, 覆盖 finalize / stop /
            # max_steps / 异常所有终结路径. 不当 message 转发, 直接发 done 并 return.
            if payload.get("_terminal"):
                yield {
                    "event": "done",
                    "data": json.dumps(
                        {
                            "status": payload.get("status", "completed"),
                            "agent_run_id": agent_run_id,
                        }
                    ),
                }
                return
            yield {
                "event": "message",
                "data": json.dumps(payload, ensure_ascii=False, default=str),
            }
            # 3b) 命中 finalize 事件后, 客户端可以自行关闭, 服务端也主动结束 generator.
            # message_type 实际值: controller `_tool_finalize` 直接写的是 "finalize",
            # `_record_step` 推的是 "react_finalize". 早年只匹配 "finalize" 但它没走
            # SSE publish 路径, 等同永不触发. 两者都接受作为兜底, 让 _terminal 失败时
            # 仍能在 react_finalize 这步退. (正常路径 _terminal 比这里更早或同时到达.)
            if payload.get("message_type") in {"finalize", "react_finalize"}:
                yield {
                    "event": "done",
                    "data": json.dumps(
                        {"status": "completed", "agent_run_id": agent_run_id}
                    ),
                }
                return

    # ping=15s: sse-starlette 内置心跳保活, 防代理 / 浏览器认为断连
    return EventSourceResponse(event_generator(), ping=15)
