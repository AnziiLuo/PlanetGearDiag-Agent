"""阶段 1：证据查询路由（``/evidence``）。

立场：列出 / 查询 EvidenceObject。阶段 3 后 evidence 数量激增，
列表接口支持 ``signal_id`` / ``evidence_type`` / ``session_id`` 过滤。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from db.repositories.evidence_repository import EvidenceRepository

router = APIRouter(prefix="/api/evidence", tags=["evidence"])


@router.get("/{session_id}")
def list_evidence(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    items = EvidenceRepository(db).list_by_session(session_id)
    return {"evidence": [x.model_dump() for x in items]}
