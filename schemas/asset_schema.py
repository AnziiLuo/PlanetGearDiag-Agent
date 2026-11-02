"""阶段 1 / 2：资产定义 schema。

阶段 1 引入了 AssetCreateRequest / AssetResponse；阶段 2 在这基础上：

- ``GearConfigModel`` 升级为新的 schemas/gear_schema.py（带 nominal_speed 等字段）；
- ``GearConfigValidatorSkill`` 会读取 AssetRecord.gear_config 做校验；
- ``ContextAgent`` 通过 AssetRepository 读出 gear_config，再喂给 Willis solver。

注意：这里没有强制要求 gear_config 完整 —— 缺失字段由阶段 2 的
``GearConfigValidatorSkill`` 给出 errors / warnings。即使配置不全，asset 仍然可以被
创建，下游 skill 才能看到完整的报错与 evidence。
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from schemas.gear_schema import GearConfigModel


class SensorConfig(BaseModel):
    """单通道传感器元数据；阶段 2 不强制 unit 字段，但 stage3+ 的频谱单位推导依赖它。"""

    channel_name: str
    sensor_type: str
    position: str | None = None
    unit: str | None = None


class AssetCreateRequest(BaseModel):
    """创建资产的请求体。``gear_config`` 默认空，鼓励先建后填。"""

    asset_name: str = Field(min_length=1)
    gearbox_type: str
    gear_config: GearConfigModel = Field(default_factory=GearConfigModel)
    sensors: list[SensorConfig] = Field(default_factory=list)


class AssetGearConfigPatchRequest(BaseModel):
    """PATCH /api/assets/{id}/gear-config 请求体 —— 部分更新.

    仅允许 gear_config 的字段; 传啥更新啥, 没传的字段保留原值. 后端 shallow merge.
    用于"创建 asset 时缺转速, 后续 signal upload 时回填 nominal_speed" 的修复路径
    (前端 sidebar reuse+upload 模式).
    """

    gear_config: GearConfigModel


class AssetResponse(BaseModel):
    """资产返回视图，对外暴露的字段都已经过 Pydantic 校验。"""

    asset_id: str
    asset_name: str
    gearbox_type: str
    gear_config: GearConfigModel
    sensors: list[SensorConfig]
    created_at: datetime | None = None
