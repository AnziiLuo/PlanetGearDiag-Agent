"""阶段三 PR 3.9: 跨模块共享类型定义。

把 ``Literal`` 与小型 TypeAlias 集中到本文件,使 ``schemas/``、``core/``、``agents/``
等共用同一份类型定义,避免重复 ``Literal[...]`` 写法。

设计要点
--------
1. 跨业务域的"语义裁剪线" Literal 在 ``schemas/_enums.py`` 中,本文件主要承载
   ``core/`` 内部用到的小型 alias (例如 frequency / order / hertz 等基础物理量
   的 axis_kind),以及未来通用的小型 TypeAlias。
2. 当某个 Literal 既被 schema 用又被 core 用,优先放在 ``schemas/_enums.py``,
   ``core/typing.py`` 仅作 re-export。
"""
from __future__ import annotations

from typing import Literal

# 频谱横轴种类(``hz`` / ``order`` / ``sec`` / ``samples``)
SpectrumAxisKind = Literal["hz", "order", "sec", "samples"]

# 数据质量等级(用于 EvidenceObject / quality skill 输出)
DataQualityLevel = Literal["good", "fair", "poor", "unusable"]

# 物理参照可靠性
ReferenceReliability = Literal["high", "medium", "low", "insufficient"]

__all__ = [
    "SpectrumAxisKind",
    "DataQualityLevel",
    "ReferenceReliability",
]
