"""阶段 1 收尾：信号查询路由（``/api/signals``）。

立场
----
``routes_upload.upload_signal`` 已实现 ``POST /api/signals/upload`` 用于落盘 +
入库；但 routes 层一直缺对应的 read 端点（``SignalRepository.get`` /
``list_by_asset`` 后端方法早就有，只是没暴露到 HTTP），导致 UI 上传后没法
"列已上传信号"或"按 ID 查信号元数据"。本模块补这两个 GET。

接口
----
- ``GET /api/signals?asset_id=...``     列某资产下所有信号（按上传时间倒序）
- ``GET /api/signals/{signal_id}``      按 ID 查单个信号

返回的都是 ``SignalRecord``（与 ``POST /upload`` 响应体里 ``signal`` 字段同型），
便于 UI / 客户端复用同一份 schema。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from db.repositories.signal_repository import SignalRepository
from schemas.signal_schema import SignalRecord

router = APIRouter(prefix="/api/signals", tags=["signals"])


@router.get("", response_model=list[SignalRecord])
def list_signals(
    asset_id: str = Query(..., description="按 asset_id 过滤"),
    db: Session = Depends(db_dep),
) -> list[SignalRecord]:
    """列出某资产下的全部信号。

    没有提供分页 —— 单 asset 信号数量级远低于需要分页的水平（典型 < 100）；
    若将来需要可加 ``limit`` / ``offset``。
    """
    return SignalRepository(db).list_by_asset(asset_id)


@router.get("/{signal_id}", response_model=SignalRecord)
def get_signal(signal_id: str, db: Session = Depends(db_dep)) -> SignalRecord:
    record = SignalRepository(db).get(signal_id)
    if record is None:
        raise HTTPException(status_code=404, detail="signal not found")
    return record
