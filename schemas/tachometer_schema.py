"""阶段 2：转速 / 键相信号 schema。

支持两类输入：
1. *脉冲信号*：键相 / 编码器输出，未来由专门的 tach loader 解析（阶段 3+ 实现）；
2. *RPM 曲线*：直接由用户上传 (time_sec, rpm) 序列。

阶段 2 暂不严格区分两类，统一用 ``rpm_series + time_series_sec`` 表示，
``TachometerQualityCheckSkill`` 会评估其可用性。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class TachometerRecord(BaseModel):
    """转速记录。

    与 ``signal_id`` 一一关联（外键）；如果用户没上传 tach，整条记录就不存在。
    阶段 2 的 tachometer_quality_check / speed_variation_check 在缺失时会返回
    ``available=False`` + warning，而不是抛错。
    """

    tachometer_id: str
    signal_id: str
    file_uri: str | None = None
    sampling_rate_hz: float | None = None
    rpm_series: list[float] = Field(default_factory=list)
    time_series_sec: list[float] = Field(default_factory=list)
