"""阶段 1 / 2：振动信号 schema。

阶段 2 不修改这里的字段，但要求：
- ``sampling_rate_hz`` 严格大于 0（采样率为 0 没有任何分析意义）；
- ``channel_names`` 至少 1 个 —— 阶段 2 的 quality skill 默认对所有通道做检查；
- ``tachometer_available`` 决定是否触发 ``tachometer_quality_check`` 与 ``speed_variation_check``
  的高置信分支。

未来扩展：阶段 3+ 引入 angular_domain 时会增加 ``time_alignment_offset_sec`` 字段，
表示振动信号与 tachometer 的初始相位偏置。

Phase 1 nominal_speed 迁移 (前端设计修改计划 §A): ``nominal_speed`` 概念上属于
采集工况, 跟信号走而不是跟资产走. 这里加 ``nominal_speed: NominalSpeed | None``
字段; 持久化在 ``signals.metadata_json["nominal_speed"]`` (不加新列, 不需要 alembic);
ContextAgent 读 signal 优先, 兜底回 ``asset.gear_config.nominal_speed`` 兼容老数据.
"""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from schemas.gear_schema import NominalSpeed

# A5 (PoC改进建议): signal_unit 受控词表 —— 标准物理单位 (可换算) + vendor 单位
# (可透传)。不在词表内的单位不拒绝 (老数据兼容), 由 unit_converter 前置归一化并
# 标 ``unit_unverified``, severity 输出据此降级。
CANONICAL_SIGNAL_UNITS: frozenset[str] = frozenset(
    {"g", "m/s2", "m/s^2", "m/s**2", "ms-2"}
)
VENDOR_PASS_THROUGH_SIGNAL_UNITS: frozenset[str] = frozenset(
    {"v", "mv", "eu", "mm/s", "inch/s", "um", "mil"}
)
KNOWN_SIGNAL_UNITS: frozenset[str] = CANONICAL_SIGNAL_UNITS | VENDOR_PASS_THROUGH_SIGNAL_UNITS


def _normalize_signal_unit(value: str) -> str:
    return (value or "").strip()


class SignalUploadMeta(BaseModel):
    """上传信号的元数据请求。``description`` 仅用于备注，不参与校验。"""

    asset_id: str
    sampling_rate_hz: float = Field(gt=0)
    signal_unit: str
    channel_names: list[str] = Field(min_length=1)
    tachometer_available: bool = False
    description: str | None = None
    # Phase 1 迁移: 转速跟信号走, 上传时附带. None 时 ContextAgent 兜底回 asset.gear_config.
    nominal_speed: NominalSpeed | None = None

    @field_validator("signal_unit")
    @classmethod
    def _strip_signal_unit(cls, value: str) -> str:
        return _normalize_signal_unit(value)


class SignalPreview(BaseModel):
    """用于前端预览的轻量 summary，避免每次都拉完整信号。"""

    sample_count: int
    channel_count: int
    duration_sec: float
    file_format: str


class SignalRecord(BaseModel):
    """SignalRepository 中的完整记录。

    阶段 2 的 quality skill 会读取 ``file_uri`` + ``sampling_rate_hz`` + ``duration_sec``，
    其中 sample_count 由 ``duration_sec * sampling_rate_hz`` 反推（阶段 1 没有持久化 N）。
    """

    signal_id: str
    asset_id: str
    file_uri: str
    sampling_rate_hz: float
    signal_unit: str
    channel_count: int
    duration_sec: float
    file_format: str
    channel_names: list[str]
    tachometer_available: bool
    description: str | None = None
    # 原始上传文件名, 来自 metadata_json["filename"]; 老信号无此字段则为 None (前端回退 signal_id).
    filename: str | None = None
    # Phase 1: 来自 metadata_json["nominal_speed"], to_schema 时反序列化.
    nominal_speed: NominalSpeed | None = None


class SignalUploadResponse(BaseModel):
    """上传响应。``warnings`` 透出由 ingest_pipeline 在解析阶段产生的提示。"""

    signal: SignalRecord
    warnings: list[str] = Field(default_factory=list)
