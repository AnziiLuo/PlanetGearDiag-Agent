"""阶段四：CritiqueStore,反证 / 替代解释存储。

CriticAgent 输出的 CritiqueRecord 在阶段 4 阶段先以"内存视图"形式提供,
供 Orchestrator / API 取用;持久化层复用 ``ContradictionRepository``。

后续若新增 ``critique_records`` 表,可以在 Repository 层增加 ``save`` 方法,
本类的接口保持不变。
"""
from __future__ import annotations

from typing import Iterable

from schemas.critique_schema import CritiqueRecord


class CritiqueStore:
    """会话级 CritiqueRecord 容器。"""

    def __init__(self, records: Iterable[CritiqueRecord] | None = None) -> None:
        self._records: list[CritiqueRecord] = list(records) if records else []

    def add(self, record: CritiqueRecord) -> None:
        """追加一条 critique 记录。"""
        self._records.append(record)

    def latest(self, target: str | None = None) -> CritiqueRecord | None:
        """返回最近一次 critique;可按 target 过滤(hypothesis_board / hypothesis / ...)。"""
        if target is None:
            return self._records[-1] if self._records else None
        for record in reversed(self._records):
            if record.target == target:
                return record
        return None

    def all(self) -> list[CritiqueRecord]:
        return list(self._records)

    def __len__(self) -> int:
        return len(self._records)
