"""阶段 2：可用分段 schema。

``segment_quality_ranker`` 会基于 saturation/missing/stationarity 评分，
为后续工具推荐使用哪些时间段。这里只是一个轻量记录：

- ``quality_score`` 越高表示该段越适合直接用于诊断；
- ``recommended_for`` 列出建议的分析域（frequency_domain / envelope_domain /
  time_frequency_domain / order_domain 等）；
- ``warnings`` 是非阻断性提示，调用方自行决定是否回避此段。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class SignalSegment(BaseModel):
    """单个推荐分段。

    阶段 2 的简化实现：每条信号只产生 1 个段（覆盖整段时长）；
    阶段 3+ 才会做精细分段切分（segment_sec / overlap）。
    """

    segment_id: str
    session_id: str
    signal_id: str
    start_sec: float
    end_sec: float
    quality_score: float
    recommended_for: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
