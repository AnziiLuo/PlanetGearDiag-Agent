"""阶段 3：峰值表统一 schema。

每条 PeakItem 表示频谱 / 阶次谱 / 倒谱中检测到的一个峰；
PeakTable 是一组同源（同一 analysis_result）的峰列表。

阶段 3 关键约束：
- ``matched_reference`` / ``relative_error`` 来自 ``peak_to_theory_matcher``
  与理论参照系的匹配，未匹配时为 ``None``；
- ``source_skill`` 标识峰由哪个 skill 生成，便于 trace 与审计；
- ``x_unit`` 与 SpectrumResult 保持一致：``hz`` / ``order`` / ``sec``。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class PeakItem(BaseModel):
    """单个频谱 / 阶次谱 / 倒谱峰。"""

    x_value: float           # 横轴位置（频率 Hz / 阶次 / 倒谱时间）
    amplitude: float         # 峰幅值
    prominence: float = 0.0  # scipy.signal.find_peaks 返回的显著性
    matched_reference: str | None = None  # 与理论参照系匹配的名字（GMF / carrier_frequency / ...）
    relative_error: float | None = None    # 与理论值的相对误差
    matched_reference_hz: float | None = None  # 匹配到的理论频率值
    matched_reference_kind: str | None = None  # mesh_center / mesh_sideband / sideband_candidate 等
    match_tolerance_hz: float | None = None    # 本次匹配使用的 Hz 容差
    match_quality: str | None = None           # exact / guarded / ambiguous_resolution 等
    ambiguous_with: list[str] | None = None    # D4a: 同容差内的竞争参照名（防跨带复现洗白误标）
    source_skill: str                      # 由哪个 skill 检测到


class PeakTable(BaseModel):
    """单个 skill 一次运行产生的峰列表。"""

    peak_table_id: str
    session_id: str
    signal_id: str
    analysis_result_id: str | None = None  # 关联的分析结果（一对一）
    x_unit: str                            # hz / order / sec
    peaks: list[PeakItem] = Field(default_factory=list)
