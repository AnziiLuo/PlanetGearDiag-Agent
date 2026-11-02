"""阶段 3：频谱 / 阶次谱 / 倒谱 / 包络谱通用 schema。

阶段 3 立场：所有谱（FFT / Welch / 阶次谱 / 倒谱 / 包络谱 / 平方包络谱）
都使用相同的 ``SpectrumResult`` 容器，调用方通过 ``x_unit`` / ``y_unit``
区分语义（``hz`` / ``order`` / ``sec``）。

⚠️ 大数组（``x_values`` / ``y_values``）依然在内存中流转，但通过 artifact 落盘
保存为 PNG / NPZ；持久化到数据库时只存 ``analysis_result.summary`` 中的标量
（max_value / min_value / 主峰列表），避免 JSON 字段爆炸。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class SpectrumResult(BaseModel):
    """通用谱结果容器。

    字段说明：
    - ``x_values`` / ``y_values``：频率轴 / 阶次轴 / 倒谱时间轴 + 对应幅值；
    - ``x_unit``：``hz`` / ``order`` / ``sec``（quefrency）；
    - ``y_unit``：``amplitude`` / ``psd`` / ``cepstrum``；
    - ``max_value`` / ``min_value``：方便 evidence summary 直接读取。
    """

    x_values: list[float] = Field(default_factory=list)
    y_values: list[float] = Field(default_factory=list)
    x_unit: str
    y_unit: str
    max_value: float
    min_value: float
