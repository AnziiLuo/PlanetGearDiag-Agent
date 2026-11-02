"""阶段 1：信号上传路由（``POST /signals/upload``）。

立场：
- 接收 multipart/form-data 文件 + JSON metadata；
- 写入 object_store + 入库 SignalRecord；
- 阶段 2 起额外校验：信号长度 / 通道一致性 / 元数据完整。

Phase 1 nominal_speed 迁移: 接收可选的 ``nominal_speed`` 字段 (JSON 字符串),
持久化进 ``signals.metadata_json["nominal_speed"]``. 转速跟信号走是概念正确的
归属, 理论计算优先读取 signal 侧转速, ``asset.gear_config.nominal_speed`` 仅作
历史数据 fallback.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.dependencies import db_dep, store_dep
from data.ingestion.ingestion_pipeline import ingest_signal_file
from data.storage.local_store import LocalObjectStore
from db.repositories.asset_repository import AssetRepository
from db.repositories.signal_repository import SignalRepository
from audit.audit_logger import AuditLogger
from schemas.gear_schema import NominalSpeed
from schemas.signal_schema import SignalUploadMeta, SignalUploadResponse

router = APIRouter(prefix="/api/signals", tags=["signals"])


@router.post("/upload", response_model=SignalUploadResponse)
async def upload_signal(
    asset_id: str = Form(...),
    sampling_rate_hz: float = Form(...),
    signal_unit: str = Form(...),
    channel_names: str = Form(...),
    tachometer_available: bool = Form(False),
    description: str = Form(""),
    # Phase 1: JSON string {"member": "...", "value": 600, "unit": "rpm"}, 可省略.
    nominal_speed: str | None = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(db_dep),
    store: LocalObjectStore = Depends(store_dep),
) -> SignalUploadResponse:
    asset_repo = AssetRepository(db)
    if asset_repo.get(asset_id) is None:
        raise HTTPException(status_code=404, detail="asset not found")

    try:
        parsed_channel_names = json.loads(channel_names)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="channel_names must be JSON array") from exc

    parsed_nominal_speed: NominalSpeed | None = None
    if nominal_speed:
        try:
            parsed_nominal_speed = NominalSpeed.model_validate(json.loads(nominal_speed))
        except (json.JSONDecodeError, ValueError) as exc:
            raise HTTPException(
                status_code=400,
                detail=f"nominal_speed must be JSON {{member, value, unit}}: {exc}",
            ) from exc

    meta = SignalUploadMeta(
        asset_id=asset_id,
        sampling_rate_hz=sampling_rate_hz,
        signal_unit=signal_unit,
        channel_names=parsed_channel_names,
        tachometer_available=tachometer_available,
        description=description or None,
        nominal_speed=parsed_nominal_speed,
    )
    raw = await file.read()
    signal, metadata, preview = ingest_signal_file(meta=meta, uploaded_bytes=raw, filename=file.filename or "upload.csv", store=store)
    saved = SignalRepository(db).create(signal, metadata=metadata, preview=preview)
    AuditLogger(db).log("signal_uploaded", payload={"signal_id": saved.signal_id, "asset_id": asset_id})
    return SignalUploadResponse(signal=saved, warnings=[])
