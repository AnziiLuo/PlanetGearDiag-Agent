"""PoC ReAct controller 的 runtime 包装层.

设计立场:
- ``agents/agentic_controller.py`` 的 ``run()`` 是单线程阻塞 for-loop, 40 步 worst
  case 数十分钟. 直接在 HTTP request 里跑会 504.
- 本层把"创建 run record / 启动 thread / 读 run+messages / cooperative stop"做成
  无状态 facade, route handler 用 db_dep 的 session 调本层, 实际 controller 在独立
  thread 内拿独立 ``SessionLocal()`` 跑.

与 ``agents/agent_runtime.py`` (13 步 pipeline runtime) 完全独立:
- 不复用 ``AgentRuntime.create_run`` (避免 13 步默认 schema 字段污染)
- 不复用 ``run_one_step`` (PoC ReAct 滚动窗口语义不允许人为单步)
"""
from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, AsyncIterator

from sqlalchemy.orm import Session

from agents.agentic_controller import AgenticController
from core.ids import new_agent_run_id
from core.run_logging import agentic_run_artifact_dir, capture_agentic_run_logs
from db.database import SessionLocal
from db.repositories.agent_message_repository import AgentMessageRepository
from db.repositories.agent_run_repository import AgentRunRepository
from db.repositories.session_repository import SessionRepository
from schemas.agent_schema import AgentRunRecord
from schemas.agentic_schema import (
    AgenticRunCreateRequest,
    AgenticRunSummary,
)

_LOG = logging.getLogger(__name__)

_RUN_MODE = "agentic_poc"


class AgenticRuntime:
    """Stateless facade for PoC AgenticController.

    每次 HTTP request 在 route handler 里 new 一个实例 (类似 AgentRuntime 模式).
    实例本身不持有跨 request 的状态; thread 状态由 db 表 + module-level 字典维护.
    """

    def __init__(self, db: Session, registry, object_store) -> None:
        self.db = db
        self.registry = registry
        self.object_store = object_store
        self.run_repo = AgentRunRepository(db)
        self.session_repo = SessionRepository(db)
        self.msg_repo = AgentMessageRepository(db)

    # ------------------------------------------------------------------
    # create / start / stop / get
    # ------------------------------------------------------------------
    def create_run(self, payload: AgenticRunCreateRequest) -> AgentRunRecord:
        """创建 ``agent_runs`` 一行, status=created. 不启动 thread."""
        session = self.session_repo.get(payload.session_id)
        if session is None:
            raise ValueError(f"session not found: {payload.session_id}")
        goal = payload.goal_override or session.user_goal
        if not goal:
            raise ValueError(
                "user_goal missing — supply goal_override or set user_goal at session creation"
            )
        record = AgentRunRecord(
            agent_run_id=new_agent_run_id(),
            session_id=payload.session_id,
            status="created",
            run_mode=_RUN_MODE,
            provider=payload.provider,
            allow_human_gate=False,  # PoC 永不接 gate
            max_steps=payload.max_steps,
            current_step_index=0,
            goal=goal,
            report_language=payload.report_language,
            last_error=None,
        )
        return self.run_repo.create(record)

    def start_async(self, agent_run_id: str) -> AgentRunRecord:
        """切 status=running 并启动后台 thread, 立即返回最新 run record.

        允许从 ``created`` 或 ``stopped`` 启动 (后者是重跑场景).
        thread 内独立 ``SessionLocal()``, 与 request 的 db 完全隔离.
        """
        run = self.run_repo.get(agent_run_id)
        if run is None:
            raise ValueError(f"agent_run not found: {agent_run_id}")
        if run.run_mode != _RUN_MODE:
            raise ValueError(
                f"agent_run {agent_run_id} has run_mode={run.run_mode!r}, "
                f"not {_RUN_MODE!r} — wrong route"
            )
        if run.status not in {"created", "stopped", "completed"}:
            raise ValueError(
                f"cannot start: agent_run status={run.status!r}, "
                "expected created/stopped/completed"
            )
        run.status = "running"
        run.current_step_index = 0
        run.last_error = None
        run = self.run_repo.update(run)

        # daemon=True: 进程退出时 thread 自动终止, 不阻塞 uvicorn 关闭.
        # 详细 db session 隔离原因见 _run_in_thread.
        thread = threading.Thread(
            target=_run_in_thread,
            args=(agent_run_id, self.registry, self.object_store),
            name=f"agentic_run_{agent_run_id}",
            daemon=True,
        )
        thread.start()
        _LOG.info("started agentic thread for run %s", agent_run_id)
        return run

    def stop(self, agent_run_id: str) -> AgentRunRecord:
        """Cooperative cancel: 写 status=stopped. controller 主循环顶部和 sleep 后
        探测此字段, 命中就 break (见 agentic_controller.run()).

        thread 不会被强制 kill — 当前正在跑的 LLM 调用完成后才退. 最坏等
        一次外部 LLM provider 调用（Codex/ACPX 首次冷启动可能较慢）。
        """
        run = self.run_repo.get(agent_run_id)
        if run is None:
            raise ValueError(f"agent_run not found: {agent_run_id}")
        if run.status in {"completed", "stopped"}:
            return run  # 幂等, 不报错
        run.status = "stopped"
        return self.run_repo.update(run)

    def get_run(self, agent_run_id: str) -> AgentRunRecord:
        run = self.run_repo.get(agent_run_id)
        if run is None:
            raise ValueError(f"agent_run not found: {agent_run_id}")
        return run

    # ------------------------------------------------------------------
    # message / summary 视图
    # ------------------------------------------------------------------
    def list_messages(self, agent_run_id: str) -> list[dict[str, Any]]:
        """返回该 run 所有 agent_messages, 按 created_at 升序."""
        msgs = self.msg_repo.list_by_run(agent_run_id)
        return [m.model_dump(mode="json") for m in msgs]

    def get_summary(self, agent_run_id: str) -> AgenticRunSummary:
        """从 agent_messages 反向重组 controller._summary() (agentic_controller.py:1644)
        的视图. controller in-memory 跑完返回的是同一结构, 但服务重启 / 跨 thread
        无法直接拿到, 这里靠 db 重组.
        """
        run = self.run_repo.get(agent_run_id)
        if run is None:
            raise ValueError(f"agent_run not found: {agent_run_id}")
        msgs = self.msg_repo.list_by_run(agent_run_id)

        skills_called: list[str] = []
        rag_questions: list[str] = []
        hypothesis_updates: list[dict[str, Any]] = []
        notes: list[str] = []
        finalized: dict[str, Any] | None = None

        for m in msgs:
            mtype = m.message_type
            try:
                content_obj = _safe_loads(m.content)
            except Exception:  # noqa: BLE001
                content_obj = None

            if mtype == "react_call_skill" and isinstance(content_obj, dict):
                # _record_step 写的 content 形如 {"thought":..., "action":..., "observation_status":...}
                action = content_obj.get("action") or {}
                args = action.get("args") if isinstance(action, dict) else None
                if isinstance(args, dict) and isinstance(args.get("name"), str):
                    skills_called.append(args["name"])
            elif mtype == "react_query_rag" and isinstance(content_obj, dict):
                action = content_obj.get("action") or {}
                args = action.get("args") if isinstance(action, dict) else None
                if isinstance(args, dict) and isinstance(args.get("question"), str):
                    rag_questions.append(args["question"])
            elif mtype == "hypothesis_update" and isinstance(content_obj, dict):
                hypothesis_updates.append(content_obj)
            elif mtype == "finding" and isinstance(content_obj, dict):
                text = content_obj.get("text")
                if isinstance(text, str):
                    notes.append(text)
            elif mtype == "finalize" and isinstance(content_obj, dict):
                finalized = content_obj

        return AgenticRunSummary(
            session_id=run.session_id,
            agent_run_id=run.agent_run_id,
            status=run.status,
            steps_used=run.current_step_index,
            max_steps=run.max_steps,
            skills_called=skills_called,
            rag_questions=rag_questions,
            hypothesis_updates=hypothesis_updates,
            notes=notes,
            finalized=finalized,
        )


# ----------------------------------------------------------------------
# Thread target — 必须是 module-level (无 self) 以避免跨 thread 共享 db
# ----------------------------------------------------------------------
def _run_in_thread(agent_run_id: str, registry, object_store) -> None:
    with SessionLocal() as db:
        run = AgentRunRepository(db).get(agent_run_id)
        if run is None:
            _LOG.error("thread cannot find agent_run %s", agent_run_id)
            return
        session_id = run.session_id
    with capture_agentic_run_logs(session_id, agent_run_id) as log_path:
        _LOG.info("agentic run %s started; per-run log=%s", agent_run_id, log_path)
        try:
            _run_in_thread_inner(agent_run_id, registry, object_store)
        finally:
            _LOG.info("agentic run %s worker finished", agent_run_id)


def _run_in_thread_inner(agent_run_id: str, registry, object_store) -> None:
    """后台线程主体. 独立 ``SessionLocal()`` (route 的 db 在 request 结束后 close).

    退出条件:
    1. controller.run() 自然结束 (finalize 或 max_steps 用尽)
    2. controller cooperative cancel (db.status=stopped, 在主循环顶部探测)
    3. 异常 — 写 last_error + status=stopped, logger.exception
    """
    db: Session = SessionLocal()
    try:
        run_repo = AgentRunRepository(db)
        run = run_repo.get(agent_run_id)
        if run is None:
            _LOG.error("thread cannot find agent_run %s", agent_run_id)
            return

        log_path = agentic_run_artifact_dir(run.session_id, agent_run_id) / "trace.jsonl"

        controller = AgenticController(
            db=db,
            registry=registry,
            object_store=object_store,
            agent_run_id=run.agent_run_id,
            session_id=run.session_id,
            user_goal=run.goal,
            max_steps=run.max_steps,
            provider_name=run.provider,
            report_language=run.report_language,
            log_path=log_path,
            persist_raw=True,
        )
        summary = controller.run()

        # controller 跑完后切 status. 用户已主动 stop 的情况尊重它的 stopped 状态.
        final_status = "stopped"  # 兜底
        latest = run_repo.get(agent_run_id)
        if latest is not None:
            if latest.status == "stopped":
                # 用户已 stop, 保持 stopped, 但 current_step_index 更新到实际跑到哪步
                latest.current_step_index = int(summary.get("steps_used") or 0)
            elif summary.get("finalized"):
                latest.status = "completed"
                latest.current_step_index = int(summary.get("steps_used") or 0)
            else:
                # 跑完 max_steps 但未 finalize, 标 stopped (与 scripts/run_agentic_poc_v2.py:180 行为一致)
                latest.status = "stopped"
                latest.current_step_index = int(summary.get("steps_used") or 0)
            run_repo.update(latest)
            final_status = latest.status
    except Exception as exc:  # noqa: BLE001
        _LOG.exception("agentic background thread failed for run %s", agent_run_id)
        final_status = "failed"
        try:
            run = AgentRunRepository(db).get(agent_run_id)
            if run is not None:
                run.status = "stopped"
                run.last_error = f"{type(exc).__name__}: {exc}"[:1000]
                AgentRunRepository(db).update(run)
                final_status = run.status
        except Exception:  # noqa: BLE001
            _LOG.exception("failed to write last_error to agent_run %s", agent_run_id)
    finally:
        # 发 SSE terminal sentinel — 让订阅的浏览器知道流结束 (无论 finalize / stop /
        # max_steps / 异常). SSE handler 收到 _terminal=True 就 yield event:done 并 return.
        # 没订阅者 / loop 未注册时 publish_event 静默跳过, 不影响 controller 收尾.
        try:
            publish_event(
                agent_run_id,
                {
                    "_terminal": True,
                    "status": final_status,
                    "agent_run_id": agent_run_id,
                },
            )
        except Exception:  # noqa: BLE001
            _LOG.debug("terminal publish failed for run %s (non-fatal)", agent_run_id)
        try:
            db.close()
        except Exception:  # noqa: BLE001
            pass


def _safe_loads(text: str) -> Any:
    import json

    return json.loads(text)


# ====================================================================
# SSE pub/sub — 让 controller thread 把 react_* message 实时推到订阅的浏览器.
#
# 跨 thread 关键:
# - controller 在 sync thread 跑 (subprocess.run + LLM + db io)
# - SSE handler 在 asyncio loop (FastAPI 主 event loop)
# - push 用 ``loop.call_soon_threadsafe(queue.put_nowait, payload)`` 跨过去
#
# 用法:
# - 启动时 (app/main.py startup hook) 调 ``register_loop(asyncio.get_running_loop())``
# - controller ``_record_step`` 末尾调 ``publish_event(run_id, payload_dict)``
# - SSE handler 内 ``async for evt in subscribe(run_id): yield evt``
#
# 内存安全:
# - 每个 queue maxsize=100, 满了 silently drop (前端 reconnect 时 SSE handler 先 dump
#   现有 db messages, drop 不会让浏览器永久丢消息)
# - subscribe 内 finally 把自己从 _SSE_QUEUES 移除, 防泄漏
# ====================================================================

_SSE_LOOP: asyncio.AbstractEventLoop | None = None
_SSE_QUEUES: dict[str, list[asyncio.Queue]] = {}
_SSE_LOCK = threading.Lock()  # 保护 _SSE_QUEUES 跨 thread 修改


def register_loop(loop: asyncio.AbstractEventLoop) -> None:
    """启动时 (FastAPI startup hook) 注册主 event loop. 让 thread 能跨过来 push."""
    global _SSE_LOOP
    _SSE_LOOP = loop
    _LOG.info("SSE loop registered: %r", loop)


def publish_event(run_id: str, payload: dict[str, Any]) -> None:
    """controller thread 调. 跨到 asyncio loop 把 payload 塞到该 run 所有订阅 queue.

    - 没有订阅者 (前端没打开 SSE): silently 跳过, 不阻塞 controller
    - loop 未 register (脚本模式, 例如 run_agentic_poc_v2): silently 跳过
    - queue 满 (订阅者吃不过来): silently drop, 不阻塞
    """
    if _SSE_LOOP is None:
        return
    with _SSE_LOCK:
        queues = list(_SSE_QUEUES.get(run_id, []))
    for q in queues:
        try:
            _SSE_LOOP.call_soon_threadsafe(_safe_put, q, payload)
        except Exception as exc:  # noqa: BLE001
            _LOG.debug("publish_event drop (run=%s): %s", run_id, exc)


def _safe_put(q: asyncio.Queue, payload: dict[str, Any]) -> None:
    """在 asyncio loop 内非阻塞 put. 满了 silently drop."""
    try:
        q.put_nowait(payload)
    except asyncio.QueueFull:
        pass


async def subscribe(run_id: str) -> AsyncIterator[dict[str, Any]]:
    """SSE handler 内 async-for. 创建 queue, yield event 直到客户端断连.

    断连或 GeneratorExit 触发 finally, queue 自动从 _SSE_QUEUES 移除.
    """
    q: asyncio.Queue = asyncio.Queue(maxsize=100)
    with _SSE_LOCK:
        _SSE_QUEUES.setdefault(run_id, []).append(q)
    try:
        while True:
            payload = await q.get()
            yield payload
    finally:
        with _SSE_LOCK:
            queues = _SSE_QUEUES.get(run_id)
            if queues is not None:
                try:
                    queues.remove(q)
                except ValueError:
                    pass
                if not queues:
                    _SSE_QUEUES.pop(run_id, None)
