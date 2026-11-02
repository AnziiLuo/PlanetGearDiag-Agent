"""阶段 1：资产元数据路由（``/assets``）。

立场：CRUD AssetMetadata（齿数 / 传动比 / 测点位置等）；
阶段 2 后被 ``planetary_kinematics`` 与 ``OrderReferenceBuilder`` 重度依赖。"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from core.ids import new_asset_id
from db.repositories.asset_repository import AssetRepository
from audit.audit_logger import AuditLogger
from schemas.asset_schema import (
    AssetCreateRequest,
    AssetGearConfigPatchRequest,
    AssetResponse,
)

router = APIRouter(prefix="/api/assets", tags=["assets"])


@router.post("", response_model=AssetResponse)
def create_asset(payload: AssetCreateRequest, db: Session = Depends(db_dep)) -> AssetResponse:
    repo = AssetRepository(db)
    asset = repo.create(new_asset_id(), payload)
    AuditLogger(db).log("asset_created", payload={"asset_id": asset.asset_id})
    return asset


@router.get("", response_model=list[AssetResponse])
def list_assets(
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    db: Session = Depends(db_dep),
) -> list[AssetResponse]:
    """列最近 ``limit`` 个 asset, 按 created_at desc. 前端"齿轮配置·历史参数"下拉用."""
    return AssetRepository(db).list_all(limit=limit)


@router.get("/{asset_id}", response_model=AssetResponse)
def get_asset(asset_id: str, db: Session = Depends(db_dep)) -> AssetResponse:
    repo = AssetRepository(db)
    asset = repo.get(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="asset not found")
    return asset


@router.patch("/{asset_id}/gear-config", response_model=AssetResponse)
def patch_asset_gear_config(
    asset_id: str,
    payload: AssetGearConfigPatchRequest,
    db: Session = Depends(db_dep),
) -> AssetResponse:
    """部分更新 asset.gear_config (shallow merge).

    用途: 前端 reuse 模式选了一个 nominal_speed 缺失的 asset, 信号上传时把转速
    回填到这个 asset, 避免 ContextAgent / fault_frequency_calculator 等失败.
    其他场景不建议修改 gear_config (会让历史 evidence 失去 grounding).
    """
    repo = AssetRepository(db)
    # 只取 payload 里 *非 None* 的字段做 partial merge; None 字段保留 asset 原值
    partial = payload.gear_config.model_dump(exclude_none=True)
    updated = repo.patch_gear_config(asset_id, partial)
    if updated is None:
        raise HTTPException(status_code=404, detail="asset not found")
    AuditLogger(db).log(
        "asset_gear_config_patched",
        payload={"asset_id": asset_id, "patched_keys": list(partial.keys())},
    )
    return updated
