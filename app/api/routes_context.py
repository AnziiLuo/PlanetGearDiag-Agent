"""阶段 2：资产上下文路由（``/asset_contexts``）。

立场：基于 AssetMetadata + OperatingCondition 派生的 asset_context；
通过 ``ContextAgent.build_context_reference`` 写入 ``theoretical_references``。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from agents.hypothesis_agent import HypothesisAgent
from agents.context_agent import ContextAgent
from app.dependencies import db_dep, registry_dep, store_dep
from data.storage.local_store import LocalObjectStore
from db.repositories.theoretical_reference_repository import TheoreticalReferenceRepository
from audit.audit_logger import AuditLogger
from skills.registry import SkillRegistry

router = APIRouter(prefix="/api/context", tags=["context"])


class ContextBuildRequest(BaseModel):
    use_nominal_speed: bool = True
    max_gmf_harmonic: int = 5
    signal_id: str | None = None


@router.post("/{session_id}/build")
def build_context(
    session_id: str,
    payload: ContextBuildRequest,
    db: Session = Depends(db_dep),
    registry: SkillRegistry = Depends(registry_dep),
    store: LocalObjectStore = Depends(store_dep),
) -> dict[str, object]:
    try:
        result = ContextAgent(db=db, registry=registry, object_store=store).build_context_reference(
            session_id=session_id,
            signal_id=payload.signal_id,
            max_gmf_harmonic=payload.max_gmf_harmonic,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    HypothesisAgent(db).update_from_new_evidence(session_id=session_id, evidence_ids=result.get("evidence_ids", []))
    AuditLogger(db).log("context_built", payload={"session_id": session_id, "reference_id": result["reference_id"]}, session_id=session_id)
    return result


@router.get("/{session_id}/reference")
def get_context_reference(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    reference = TheoreticalReferenceRepository(db).get_by_session(session_id)
    if reference is None:
        raise HTTPException(status_code=404, detail="reference not found")
    return reference.model_dump(mode="json")


@router.get("/{session_id}/gear-validation")
def get_context_validation(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    reference = TheoreticalReferenceRepository(db).get_by_session(session_id)
    if reference is None:
        raise HTTPException(status_code=404, detail="reference not found")
    return {"reference_id": reference.reference_id, "reliability": reference.reliability, "warnings": reference.warnings}
