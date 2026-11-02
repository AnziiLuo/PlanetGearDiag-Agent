"""阶段 3+：工具/skill 注册路由（``/tools``）。

立场：
- 列出 SkillRegistry 中所有 skill 的 ActionCard；
- 阶段 5 ToolSelectionAgent 通过本路由获取工具描述。

阶段 5 PR 5.2：与 ``POST /api/analysis/run`` 的关系明示
-----------------------------------------------------
- ``POST /api/tools/{skill_name}/run``（本路由）：**通用 skill 执行入口**。
  传入任意 ``skill_name`` 触发 ``SignalAgent.run_skill``。响应是 ``SkillRunResponse``，
  字段为 ``tool_call_id`` / ``evidence_ids``，**不含 ``analysis_result_id`` /
  ``artifact_uris``**（``app模块分析与修改.md §5.4 D1`` 已识别此差异）。
- ``POST /api/analysis/run``：带 ``signal_selection`` 强约束的"分析专用"入口，
  内部仍调 ``SignalAgent.run_skill``，但事后扫描 AnalysisResult / Artifact 把
  ``analysis_result_id`` / ``artifact_uris`` 填进响应，便于前端 spectrum / order
  页面直接拿到资源 URI。

两端点保留共存：通用 skill 调用走本路由；DSP 分析类 skill（fft / welch_psd /
envelope / order）若需要 artifact_uri 走 ``/api/analysis/run``。本阶段不合并
（方案 §6.4 排除）。
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from agents.signal_agent import SignalAgent
from app.dependencies import db_dep, registry_dep, store_dep
from data.storage.local_store import LocalObjectStore
from audit.audit_logger import AuditLogger
from schemas.skill_schema import SkillRunRequest, SkillRunResponse
from skills.registry import SkillRegistry

router = APIRouter(prefix="/api/tools", tags=["tools"])


@router.get("")
def list_tools(registry: SkillRegistry = Depends(registry_dep)) -> dict[str, object]:
    return {"tools": registry.list_action_cards()}


@router.post("/{skill_name}/run", response_model=SkillRunResponse)
def run_tool(
    skill_name: str,
    payload: SkillRunRequest,
    db: Session = Depends(db_dep),
    registry: SkillRegistry = Depends(registry_dep),
    store: LocalObjectStore = Depends(store_dep),
) -> SkillRunResponse:
    if not payload.diagnostic_question.strip():
        raise HTTPException(status_code=400, detail="diagnostic_question is required")

    agent = SignalAgent(db=db, registry=registry, object_store=store)
    try:
        result = agent.run_skill(
            session_id=payload.session_id,
            skill_name=skill_name,
            diagnostic_question=payload.diagnostic_question,
            parameters=payload.parameters,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    AuditLogger(db).log(
        "tool_call_finished",
        payload={
            "tool_call_id": result.tool_call_id,
            "skill_name": skill_name,
            "status": result.status,
        },
        session_id=payload.session_id,
    )
    for evidence_id in result.evidence_ids:
        AuditLogger(db).log(
            "evidence_created",
            payload={"evidence_id": evidence_id, "source_skill": skill_name},
            session_id=payload.session_id,
        )
    return result
