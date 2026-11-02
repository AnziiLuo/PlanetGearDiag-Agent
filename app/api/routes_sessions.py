"""阶段 1：诊断会话路由（``/sessions``）。

立场：CRUD DiagnosticSession；阶段 5 起绑定 OrchestratorAgent 状态机。

阶段 5 PR 5.3：把"启动 session"内 4 步副作用（SessionRepository.create +
BlackboardStateManager.initialize + HypothesisAgent.initialize_session +
AuditLogger）下沉到 ``app/_helpers/start_session.py:start_session_atomic``。
路由层只负责 HTTP 边界（HTTPException 转换）；helper 内部做 best-effort
事务回滚（任何一步失败时清理半初始化的 session 行）。

新前端 (前端设计修改计划.md M1) 新增 2 个只读 GET 端点:
- ``GET /api/diagnosis/sessions`` 列最近会话, 前端"诊断会话历史"下拉用
- ``GET /api/diagnosis/goal-history`` 列不同 user_goal, 前端"诊断目标·历史"下拉用
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app._helpers.start_session import (
    SessionStartValidationError,
    start_session_atomic,
)
from app.dependencies import db_dep
from db.repositories.session_repository import SessionRepository
from schemas.session_schema import DiagnosticSessionCreateRequest, DiagnosticSessionResponse

router = APIRouter(prefix="/api/diagnosis", tags=["diagnosis"])


@router.post("/start", response_model=DiagnosticSessionResponse)
def start_session(
    payload: DiagnosticSessionCreateRequest, db: Session = Depends(db_dep)
) -> DiagnosticSessionResponse:
    try:
        return start_session_atomic(payload, db=db)
    except SessionStartValidationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/sessions", response_model=list[DiagnosticSessionResponse])
def list_sessions(
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    asset_id: Annotated[str | None, Query()] = None,
    db: Session = Depends(db_dep),
) -> list[DiagnosticSessionResponse]:
    """列最近 ``limit`` 个 session, 按 created_at desc. 可按 asset_id 过滤."""
    return SessionRepository(db).list_recent(limit=limit, asset_id=asset_id)


@router.get("/sessions/{session_id}", response_model=DiagnosticSessionResponse)
def get_session(session_id: str, db: Session = Depends(db_dep)) -> DiagnosticSessionResponse:
    """单个 session (P2-3 前端违规边带需要 session→asset_id→gear_config 两跳)."""
    session = SessionRepository(db).get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"session {session_id} not found")
    return session


@router.get("/goal-history", response_model=list[str])
def list_goal_history(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(db_dep),
) -> list[str]:
    """列近期不同的 user_goal, 按最后一次使用时间 desc. 前端目标历史下拉用."""
    return SessionRepository(db).list_distinct_goals(limit=limit)
