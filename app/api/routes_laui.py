"""阶段 6+：自然语言交互（LaUI）路由（``/laui``）。

立场：
- 提供 chat-like 交互入口；
- 内部调用 OrchestratorAgent 执行用户请求并流式返回。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from app.laui.laui_state_builder import LAUIStateBuilder


router = APIRouter(prefix="/api/laui", tags=["laui"])


@router.get("/session/{session_id}")
def laui_for_session(session_id: str, db: Session = Depends(db_dep)) -> dict:
    state = LAUIStateBuilder(db).build(session_id=session_id)
    return state.model_dump(mode="json")


@router.get("/session/{session_id}/agent-run/{agent_run_id}")
def laui_for_agent_run(
    session_id: str, agent_run_id: str, db: Session = Depends(db_dep)
) -> dict:
    state = LAUIStateBuilder(db).build(session_id=session_id, agent_run_id=agent_run_id)
    return state.model_dump(mode="json")


@router.get("/session/{session_id}/report/{report_id}")
def laui_for_report(
    session_id: str, report_id: str, db: Session = Depends(db_dep)
) -> dict:
    state = LAUIStateBuilder(db).build(session_id=session_id, report_id=report_id)
    return state.model_dump(mode="json")
