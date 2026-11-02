"""阶段 2：理论参照系 schema。

把 *物理参照系* 的全部输出（构件转速、GMF、边带候选、阶次参考）聚合到一个
``TheoreticalReference`` 对象中。该对象会持久化到 ``theoretical_references`` 表，
并写入 BlackboardState 的 ``theoretical_reference_id``。

⚠️ 阶段 2 重要边界：
- 所有字段都只是"理论估计"，不能视为故障证据；
- ``reliability`` 必须显式标注，``geometry_uncertainty_checker`` 会写入；
- 后续 evidence 必须在 ``does_not_prove`` 中包含 ``gear_fault``、
  ``gmf_peak_observed`` 等，防止 ReportAgent 误把它们当成结论。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from schemas.gear_schema import NominalSpeed


class MemberSpeed(BaseModel):
    """单个行星齿轮构件的转速记录。

    内部统一使用 Hz（带正负号），同时给出 rpm 便于 UI 展示。
    """

    member: str       # sun / ring / carrier / planet_spin
    speed_hz: float   # 保留正负号
    speed_rpm: float  # = speed_hz * 60


class MeshFrequencyReference(BaseModel):
    """GMF 与谐波列表（默认 5 阶，由 ``configs/theoretical_reference.yaml`` 配置）。"""

    value_hz: float
    harmonics_hz: list[float] = Field(default_factory=list)


class SidebandCandidate(BaseModel):
    """边带候选（不等于实测峰）。

    ``reliability`` 反映物理推导本身的可信度：
    - ``high``：carrier_frequency / sun_relative_to_carrier；
    - ``medium``：planet_spin_frequency_abs / planet_pass_frequency；
    - ``low`` / ``insufficient``：缺关键参数（例如 planet_count 缺失时
      planet_pass_frequency 仍输出，但等级不再是 high）。
    """

    name: str
    value_hz: float
    reliability: Literal["high", "medium", "low", "insufficient"] = "medium"


class OrderReferenceItem(BaseModel):
    """阶次参考项 —— 把频率除以输入件转速。当输入速度为 0 时，整张表为空。"""

    name: str
    value_order: float


class SpeedReference(BaseModel):
    nominal_speed: NominalSpeed | None = None
    source: Literal["signal", "asset", "missing"] = "missing"
    source_path: str | None = None
    signal_id: str | None = None
    asset_id: str | None = None
    fallback_used: bool = False
    warnings: list[str] = Field(default_factory=list)


class TheoreticalReference(BaseModel):
    """阶段 2 的最终物理参照系产物。

    持久化策略：以 ``reference_id`` 为主键 upsert，``session_id`` 上有索引。
    Blackboard 中只保留最新 ``reference_id``，旧版本仍可在表中追溯。
    """

    reference_id: str
    session_id: str
    signal_id: str | None = None
    reliability: Literal["high", "medium", "low", "insufficient"]
    member_speeds: list[MemberSpeed] = Field(default_factory=list)
    mesh_frequency: MeshFrequencyReference
    sideband_candidates: list[SidebandCandidate] = Field(default_factory=list)
    order_references: list[OrderReferenceItem] = Field(default_factory=list)
    speed_reference: SpeedReference | None = None
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
