"""阶段 3：峰表路由（``/peak_tables``）。

立场：
- 阶段 3 频谱 / 阶次域 / 包络谱 skill 输出 PeakTable；
- 路由提供按 ``analysis_result_id`` 查表能力，UI 用于渲染 peak 表格。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from db.repositories.peak_table_repository import PeakTableRepository

router = APIRouter(prefix="/api/peak-tables", tags=["peak-tables"])


@router.get("/{peak_table_id}")
def get_peak_table(peak_table_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    item = PeakTableRepository(db).get(peak_table_id)
    if item is None:
        raise HTTPException(status_code=404, detail="peak table not found")
    return item.model_dump(mode="json")


@router.get("/session/{session_id}")
def list_session_peak_tables(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    items = PeakTableRepository(db).list_by_session(session_id)
    return {"peak_tables": [item.model_dump(mode="json") for item in items]}
