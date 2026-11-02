"""阶段 2：信号分段路由（``/signals/{id}/segments``）。

立场：
- 列出 SegmentQualityRanker 推荐的稳态分段；
- 阶段 3 skill 通过 ``signal_selection.segment_id`` 引用。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from db.repositories.segment_repository import SegmentRepository

router = APIRouter(prefix="/api/segments", tags=["segments"])


@router.get("/{session_id}")
def list_segments(session_id: str, db: Session = Depends(db_dep)) -> list[dict[str, object]]:
    return [x.model_dump(mode="json") for x in SegmentRepository(db).list_by_session(session_id)]


@router.get("/{session_id}/{signal_id}")
def list_signal_segments(session_id: str, signal_id: str, db: Session = Depends(db_dep)) -> list[dict[str, object]]:
    return [x.model_dump(mode="json") for x in SegmentRepository(db).list_by_signal(session_id, signal_id)]
