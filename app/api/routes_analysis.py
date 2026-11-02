"""阶段 3：分析结果路由（``/analysis_results``）。

立场：
- 列出 AnalysisResult（每次 skill 调用一条）；
- 阶段 3 频谱 / 阶次 / 包络 skill 输出全在这里查；
- 支持按 ``signal_id`` / ``skill_name`` / ``session_id`` 过滤。

阶段 5 PR 5.2：与 ``POST /api/tools/{skill_name}/run`` 的关系明示
---------------------------------------------------------------
本路由 ``POST /api/analysis/run`` 是带 **强约束 signal_selection** 的"分析专用"
入口；内部仍调 ``SignalAgent.run_skill``（与 ``routes_tools`` 同源），但事后
扫描 ``AnalysisResultRepository`` / ``ArtifactRepository`` 把 ``analysis_result_id``
/ ``artifact_uris`` 填进响应。前端 DSP 分析（spectrum / order / envelope）
应优先走本路由，因为它直接返回可下载的 artifact URI。

通用 skill 调用（context skill / quality skill / RAG tool）走 ``/api/tools/{name}/run``，
那里响应只含 ``tool_call_id`` / ``evidence_ids``，不需要分析产物 URI。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from agents.signal_agent import SignalAgent
from app.dependencies import db_dep, registry_dep, store_dep
from data.storage.local_store import LocalObjectStore
from db.repositories.analysis_result_repository import AnalysisResultRepository
from db.repositories.artifact_repository import ArtifactRepository
from audit.audit_logger import AuditLogger
from schemas.analysis_schema import AnalysisRunRequest, AnalysisRunResponse
from skills.registry import SkillRegistry

router = APIRouter(prefix="/api/analysis", tags=["analysis"])


@router.post("/run", response_model=AnalysisRunResponse)
def run_analysis(
    payload: AnalysisRunRequest,
    db: Session = Depends(db_dep),
    registry: SkillRegistry = Depends(registry_dep),
    store: LocalObjectStore = Depends(store_dep),
) -> AnalysisRunResponse:
    if not payload.diagnostic_question.strip():
        raise HTTPException(status_code=400, detail="diagnostic_question is required")

    agent = SignalAgent(db=db, registry=registry, object_store=store)
    existing_ids = {
        item.analysis_result_id
        for item in AnalysisResultRepository(db).list_by_session(payload.session_id)
    }
    parameters = dict(payload.parameters)
    parameters["signal_selection"] = payload.signal_selection.model_dump()
    parameters["diagnostic_question"] = payload.diagnostic_question
    try:
        result = agent.run_skill(
            session_id=payload.session_id,
            skill_name=payload.skill_name,
            diagnostic_question=payload.diagnostic_question,
            parameters=parameters,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    analysis_results = AnalysisResultRepository(db).list_by_session(payload.session_id)
    matching = [
        item
        for item in analysis_results
        if item.analysis_result_id not in existing_ids and item.signal_selection == payload.signal_selection
    ]
    analysis = matching[-1] if matching else None
    if analysis is None:
        fallback_matching = [item for item in analysis_results if item.signal_selection == payload.signal_selection]
        analysis = fallback_matching[-1] if fallback_matching else None
    if analysis is None:
        raise HTTPException(status_code=500, detail="analysis result was not persisted")
    artifact_uris = [
        item.uri
        for item in ArtifactRepository(db).list_by_session(payload.session_id)
        if item.analysis_result_id == analysis.analysis_result_id
    ]

    AuditLogger(db).log(
        "analysis_finished",
        payload={
            "tool_call_id": result.tool_call_id,
            "analysis_result_id": analysis.analysis_result_id,
            "skill_name": payload.skill_name,
            "status": result.status,
        },
        session_id=payload.session_id,
    )
    return AnalysisRunResponse(
        tool_call_id=result.tool_call_id,
        analysis_result_id=analysis.analysis_result_id,
        status=result.status,
        artifact_uris=artifact_uris,
        peak_table_id=analysis.peak_table_id,
        evidence_ids=result.evidence_ids,
    )


@router.get("/{analysis_result_id}")
def get_analysis_result(
    analysis_result_id: str,
    db: Session = Depends(db_dep),
) -> dict[str, object]:
    item = AnalysisResultRepository(db).get(analysis_result_id)
    if item is None:
        raise HTTPException(status_code=404, detail="analysis result not found")
    return item.model_dump(mode="json")


@router.get("/session/{session_id}")
def list_session_analysis(
    session_id: str,
    db: Session = Depends(db_dep),
) -> dict[str, object]:
    items = AnalysisResultRepository(db).list_by_session(session_id)
    return {"analysis_results": [item.model_dump(mode="json") for item in items]}
