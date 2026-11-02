"""阶段 3：TSA（Time-Synchronous Average）结果 schema。

阶段 3 仅实现简化的 shaft-TSA / gearmesh-TSA：
- 按 ``samples_per_cycle`` 把信号 reshape 为 ``(cycle_count, samples_per_cycle)``；
- 沿 axis=0 做平均得到 ``averaged_signal``；
- 残差 = 原始 - 平均（broadcasted），保留为 ``residual_signal``。

行星齿轮专用 planetary TSA（vibration separation）属于阶段 5+ 高级方法，
不在本 schema 范围内。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class TSAResult(BaseModel):
    """同步平均结果。

    - ``reference_member``：同步基准（shaft / gearmesh）；
    - ``samples_per_cycle``：每个周期的样本数；
    - ``cycle_count``：参与平均的周期数（若 < 2 则 averaged/residual 都为空）；
    - ``averaged_signal``：长度 = ``samples_per_cycle`` 的平均波形；
    - ``residual_signal``：长度 = ``cycle_count * samples_per_cycle`` 的残差。
    """

    reference_member: str
    samples_per_cycle: int
    cycle_count: int
    averaged_signal: list[float] = Field(default_factory=list)
    residual_signal: list[float] = Field(default_factory=list)
