from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import AssetModel
from schemas.asset_schema import AssetCreateRequest, AssetResponse, SensorConfig
from schemas.gear_schema import GearConfigModel


class AssetRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, asset_id: str, payload: AssetCreateRequest) -> AssetResponse:
        model = AssetModel(
            asset_id=asset_id,
            asset_name=payload.asset_name,
            gearbox_type=payload.gearbox_type,
            gear_config=payload.gear_config.model_dump(),
            sensors=[x.model_dump() for x in payload.sensors],
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, asset_id: str) -> AssetResponse | None:
        model = self.db.get(AssetModel, asset_id)
        return self.to_schema(model) if model else None

    def list_all(self, limit: int = 50) -> list[AssetResponse]:
        """新前端"齿轮配置·历史参数"下拉用. 按 created_at desc."""
        rows = self.db.scalars(
            select(AssetModel).order_by(AssetModel.created_at.desc()).limit(limit)
        ).all()
        return [self.to_schema(row) for row in rows]

    def patch_gear_config(
        self,
        asset_id: str,
        partial: dict[str, object],
    ) -> AssetResponse | None:
        """部分更新 gear_config —— shallow merge.

        用途: 创建 asset 时 nominal_speed 缺失, 后续 signal upload 拿到转速后回填.
        合并语义: partial 里 key 覆盖原值; 没传的 key 保留. None 视为"显式清空"会写入.
        其他字段 (asset_name / gearbox_type / sensors) 不动.
        """
        model = self.db.get(AssetModel, asset_id)
        if model is None:
            return None
        current = dict(model.gear_config or {})
        current.update(partial)
        model.gear_config = current
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    @staticmethod
    def to_schema(model: AssetModel) -> AssetResponse:
        return AssetResponse(
            asset_id=model.asset_id,
            asset_name=model.asset_name,
            gearbox_type=model.gearbox_type,
            gear_config=GearConfigModel.model_validate(model.gear_config or {}),
            sensors=[SensorConfig.model_validate(x) for x in (model.sensors or [])],
            created_at=model.created_at,
        )
