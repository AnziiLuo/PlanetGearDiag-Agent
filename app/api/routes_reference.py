"""阶段 4：理论参考路由（``/theoretical_reference``）。

立场：
- 列出 ``planetary_kinematics`` 推导出的频率族（GMF、fc、fp、fs 等）；
- 阶段 3 skill ``peak_to_theory_matcher`` 通过本路由查参考。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from db.repositories.theoretical_reference_repository import TheoreticalReferenceRepository

router = APIRouter(prefix="/api/reference", tags=["reference"])


def _get_reference(session_id: str, db: Session):
    reference = TheoreticalReferenceRepository(db).get_by_session(session_id)
    if reference is None:
        raise HTTPException(status_code=404, detail="reference not found")
    return reference


@router.get("/{session_id}/frequencies")
def get_reference_frequencies(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    reference = _get_reference(session_id, db)
    return {
        "reference_id": reference.reference_id,
        "member_speeds": [x.model_dump() for x in reference.member_speeds],
        "mesh_frequency": reference.mesh_frequency.model_dump(),
    }


@router.get("/{session_id}/orders")
def get_reference_orders(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    reference = _get_reference(session_id, db)
    return {"reference_id": reference.reference_id, "order_references": [x.model_dump() for x in reference.order_references]}


@router.get("/{session_id}/sidebands")
def get_reference_sidebands(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    reference = _get_reference(session_id, db)
    return {"reference_id": reference.reference_id, "sideband_candidates": [x.model_dump() for x in reference.sideband_candidates]}
