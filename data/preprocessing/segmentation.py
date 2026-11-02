"""阶段 2：分段构造工具（``data.preprocessing.segmentation``）。

``SegmentQualityRankerSkill`` 暂时只输出"覆盖整段时长的 1 个段"。本模块封装这个
最小构造，统一字段填充：

- ``start_sec=0`` / ``end_sec=duration_sec``；
- ``recommended_for`` / ``warnings`` 由调用方传入。

阶段 3+ 引入精细切分（segment_sec / overlap）时再扩展为 ``build_segments(...)``，
保留现有 API 不动。
"""
from __future__ import annotations

from schemas.segment_schema import SignalSegment


def build_single_segment(
    segment_id: str,
    session_id: str,
    signal_id: str,
    duration_sec: float,
    quality_score: float,
    recommended_for: list[str],
    warnings: list[str],
) -> SignalSegment:
    """构造覆盖整段时长的 SignalSegment（阶段 2 的简化策略）。"""
    return SignalSegment(
        segment_id=segment_id,
        session_id=session_id,
        signal_id=signal_id,
        start_sec=0.0,
        end_sec=duration_sec,
        quality_score=quality_score,
        recommended_for=recommended_for,
        warnings=warnings,
    )
