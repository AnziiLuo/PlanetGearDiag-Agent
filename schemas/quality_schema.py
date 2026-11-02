"""数据质量结果 schema。

每个 quality skill 输出独立的子模型 (Sampling/Missing/Saturation/...),
PoC 持久化到 ``quality_reports`` 表; Blackboard 中 ``quality_report_ids``
累积每次运行的报告 ID.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


QualityLevel = Literal["good", "fair", "poor", "unknown"]


class SamplingQuality(BaseModel):
    """采样率 / 时长 / 频率分辨率综合判定."""

    sampling_rate_hz: float
    nyquist_hz: float
    frequency_resolution_hz: float
    sampling_sufficient: bool
    quality_level: QualityLevel


class MissingValueQuality(BaseModel):
    """NaN / Inf 比例统计."""

    missing_ratio: float
    nan_count: int
    inf_count: int
    quality_level: QualityLevel


class SaturationQuality(BaseModel):
    """饱和 / 削顶检测结果."""

    saturation_flag: bool
    clipping_ratio_max: float
    flatline_ratio: float
    quality_level: QualityLevel


class StationarityQuality(BaseModel):
    """平稳性等级 + 推荐分析域."""

    stationarity_level: Literal[
        "stationary", "quasi_stationary", "non_stationary", "unknown"
    ]
    rms_variation_score: float
    recommended_analysis_domain: list[str] = Field(default_factory=list)


class SpeedVariationQuality(BaseModel):
    """转速波动结果 (PR 1.5 字段已合并)."""

    source: Literal["nominal", "tachometer", "unknown"]
    speed_condition: Literal[
        "constant_or_low_variation", "variable_speed", "unknown"
    ]
    variation_ratio: float | None = None
    warnings: list[str] = Field(default_factory=list)
    mean_rpm: float | None = None
    is_variable_speed: bool = False
    variation_percent: float | None = None


class TachometerQuality(BaseModel):
    """转速/键相信号可用性 (PR 1.5 字段已合并)."""

    available: bool
    quality_level: QualityLevel
    sample_count: int = 0
    warnings: list[str] = Field(default_factory=list)
    phase_curve_available: bool = False
    mean_rpm: float | None = None


class DataQualitySummary(BaseModel):
    """数据质量层最终聚合产物, 持久化到 ``quality_reports`` 表."""

    quality_report_id: str
    session_id: str
    signal_id: str
    overall_quality: QualityLevel
    sampling: SamplingQuality
    missing: MissingValueQuality
    saturation: SaturationQuality
    stationarity: StationarityQuality
    speed_variation: SpeedVariationQuality
    tachometer: TachometerQuality
    recommended_analysis_domain: list[str] = Field(default_factory=list)
    global_warnings: list[str] = Field(default_factory=list)
    contraindications: list[str] = Field(default_factory=list)
