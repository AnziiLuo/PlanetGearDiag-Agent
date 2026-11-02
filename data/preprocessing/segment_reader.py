"""阶段 3：分段读取器（``data.preprocessing.segment_reader``）。

阶段 3 的所有 skill 都遵循同一约定：

    signal_id + channel_name + (segment_id 可选) → np.ndarray

``SegmentReader`` 把这条约定封装起来：

1. 通过 ``SignalReader`` 读出整段信号；
2. 按 ``channel_name`` 取出对应通道（一维数组）；
3. 若给了 ``segment_id``，按 ``start_sec * fs`` ~ ``end_sec * fs`` 切片。

阶段 3 立场：
- 优先使用 segment_id（来自阶段 2 的 SegmentQualityRanker 推荐）；
- 缺 segment_id 时退化为整段；
- 通道不存在 / 分段不存在 → 抛 ValueError，由 SignalAgent 捕获标记 ToolCall failed。
"""
from __future__ import annotations

import numpy as np

from data.preprocessing.signal_reader import SignalReader
from db.repositories.segment_repository import SegmentRepository
from schemas.signal_schema import SignalRecord


class SegmentReader:
    """信号 + 通道 + 分段 → 一维 numpy 数组。"""

    def __init__(self, signal_reader: SignalReader, segment_repository: SegmentRepository):
        self.signal_reader = signal_reader
        self.segment_repository = segment_repository

    def read(
        self,
        signal: SignalRecord,
        channel_name: str | None,
        segment_id: str | None = None,
    ) -> np.ndarray:
        """读取指定通道的指定分段。

        ``channel_name`` 取值约定：
        - ``None`` 且信号仅 1 通道 → 自动取唯一通道（避免在单列数据上强制要求）；
        - ``None`` 且多通道 → 抛 ValueError 让调用方明确指定；
        - 字符串：先精确匹配；不命中则做大小写不敏感匹配（``"ch1"`` 对 ``"CH1"``）；
          仍不命中抛 ValueError 并把可用通道列出。
        """
        # 第 1 步：读整段二维数组（shape = (N, channel_count)）
        data = self.signal_reader.read(signal.file_uri)
        resolved_channel = self._resolve_channel_name(channel_name, signal.channel_names)
        # 第 2 步：取对应列 → 一维数组
        channel_idx = signal.channel_names.index(resolved_channel)
        channel_data = data[:, channel_idx]
        if segment_id is None:
            # 阶段 3 允许缺 segment_id（整段分析），但建议优先用阶段 2 推荐分段
            return channel_data
        # 第 3 步：按 segment 的时间范围切片
        segment = self.segment_repository.get(segment_id)
        if segment is None:
            raise ValueError(f"segment not found: {segment_id}")
        start = int(segment.start_sec * signal.sampling_rate_hz)
        end = int(segment.end_sec * signal.sampling_rate_hz)
        return channel_data[start:end]

    @staticmethod
    def _resolve_channel_name(channel_name: str | None, available: list[str]) -> str:
        if not available:
            raise ValueError("signal has no channels")
        if channel_name is None or channel_name == "":
            if len(available) == 1:
                return available[0]
            raise ValueError(
                f"channel_name required for multi-channel signal; available: {available}"
            )
        if channel_name in available:
            return channel_name
        # 大小写不敏感兜底（用户上传 "CH1" 但 LLM/UI 给 "ch1"）
        lower_map = {c.lower(): c for c in available}
        ci = lower_map.get(channel_name.lower())
        if ci is not None:
            return ci
        raise ValueError(
            f"channel not found: {channel_name!r}; available: {available}"
        )
