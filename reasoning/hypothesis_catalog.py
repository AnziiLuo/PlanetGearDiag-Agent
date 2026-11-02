"""阶段三收敛: 候选故障假设目录,从 ``configs/hypothesis_space.yaml`` 加载。

阶段 1/2 这里曾保存内联 Python ``CATALOG`` 字面量;阶段 3 把单一真相迁移到
``configs/hypothesis_space.yaml``,本模块只剩 yaml -> ``HypothesisDefinition``
对象列表的 thin loader。

API 保留:
- ``HypothesisDefinition``: 单条候选假设的内联定义
- ``normalized_catalog()``: 返回归一化后的 catalog,使所有 prior 之和等于 1

CATALOG 共 14 项,涵盖:
- 4 类齿轮局部故障(sun/ring/planet/planet_bearing)
- 1 项中间观察(carrier_modulation_only)
- 7 项非故障/上下文解释(load_fluctuation/sensor_mount_looseness 等)
- 2 项分布式/机械调制扩展(distributed_gear_wear/shaft_or_mechanical_modulation)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.config import load_hypothesis_space_config


@dataclass(frozen=True)
class HypothesisDefinition:
    """单条候选假设的内联定义。"""

    name: str
    description: str
    prior: float
    assumptions: list[str]
    default_missing_evidence: list[str]
    default_alternatives: list[str]


def _coerce_str_list(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(item) for item in raw]
    return []


def load_catalog() -> list[HypothesisDefinition]:
    """从 ``configs/hypothesis_space.yaml`` 加载候选假设目录。"""
    config = load_hypothesis_space_config()
    hypotheses = config.get("hypotheses") if isinstance(config, dict) else None
    if not isinstance(hypotheses, dict):
        return []
    catalog: list[HypothesisDefinition] = []
    for name, payload in hypotheses.items():
        if not isinstance(payload, dict):
            continue
        prior_raw = payload.get("prior", 0.0)
        try:
            prior = float(prior_raw)
        except (TypeError, ValueError):
            prior = 0.0
        catalog.append(
            HypothesisDefinition(
                name=str(name),
                description=str(payload.get("description", "")),
                prior=prior,
                assumptions=_coerce_str_list(payload.get("assumptions")),
                default_missing_evidence=_coerce_str_list(payload.get("default_missing_evidence")),
                default_alternatives=_coerce_str_list(payload.get("default_alternatives")),
            )
        )
    return catalog


def normalized_catalog() -> list[HypothesisDefinition]:
    """返回归一化后的 catalog,使所有 prior 之和等于 1。"""
    catalog = load_catalog()
    total = sum(item.prior for item in catalog) or 1.0
    return [
        HypothesisDefinition(
            name=item.name,
            description=item.description,
            prior=item.prior / total,
            assumptions=item.assumptions,
            default_missing_evidence=item.default_missing_evidence,
            default_alternatives=item.default_alternatives,
        )
        for item in catalog
    ]
