"""阶段三收敛:假设评分核心,SUPPORT_MAP 从 ``configs/evidence_ontology.yaml`` 加载。

阶段 1/2 这里曾保存内联 Python ``SUPPORT_MAP`` 字典;阶段 3 把单一真相迁移到
``configs/evidence_ontology.yaml``,本模块只剩 yaml -> ``MappingRule`` 列表的
thin loader,以及评分函数 ``calculate_support_score``。

阶段 4 的评分原则:
- 评分 = prior + Σ(support_strength * confidence_hint) - 反证 - 缺证 + 一致性奖励
- 评分不是概率,只是"在当前证据下的支持度"
- 单一 evidence 不能让具体故障得到 high confidence
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.config import load_evidence_ontology_config
from schemas.evidence_schema import EvidenceObject


@dataclass(frozen=True)
class MappingRule:
    """SUPPORT_MAP 中的一条映射规则。

    - ``hypothesis_name``: 该 evidence 默认支持/反驳的假设名(对应 catalog.name)
    - ``weight``        : 正数表示支持,负数表示反驳;绝对值 <=1
    - ``rationale``     : 自然语言说明,用于 UI / 报告引用
    """

    hypothesis_name: str
    weight: float
    rationale: str


def _build_support_map() -> dict[str, list[MappingRule]]:
    """从 ``configs/evidence_ontology.yaml`` 构建 evidence_type → MappingRule 列表。

    yaml 中每个 evidence_type 的 ``supports`` 段产生 ``weight > 0`` 规则,
    ``refutes`` 段产生 ``weight < 0`` 规则。``description`` 字段作为 rationale
    的一部分,以保留专家可读语义。
    """
    config = load_evidence_ontology_config()
    types = config.get("evidence_types") if isinstance(config, dict) else None
    if not isinstance(types, dict):
        return {}
    support_map: dict[str, list[MappingRule]] = {}
    for evidence_type, payload in types.items():
        if not isinstance(payload, dict):
            continue
        rules: list[MappingRule] = []
        description = str(payload.get("description", ""))
        supports = payload.get("supports", {}) or {}
        if isinstance(supports, dict):
            for hypothesis_name, weight in supports.items():
                try:
                    weight_value = float(weight)
                except (TypeError, ValueError):
                    continue
                rationale = description or f"{evidence_type} supports {hypothesis_name}."
                rules.append(MappingRule(str(hypothesis_name), weight_value, rationale))
        refutes = payload.get("refutes", {}) or {}
        if isinstance(refutes, dict):
            for hypothesis_name, weight in refutes.items():
                try:
                    weight_value = float(weight)
                except (TypeError, ValueError):
                    continue
                rationale = description or f"{evidence_type} refutes {hypothesis_name}."
                rules.append(MappingRule(str(hypothesis_name), -abs(weight_value), rationale))
        if rules:
            support_map[str(evidence_type)] = rules
    return support_map


def support_rules_for_evidence(evidence_type: str) -> list[MappingRule]:
    """按 evidence_type 取该证据默认对哪些假设的支持/反驳规则。

    每次调用都从 yaml 读 (``load_evidence_ontology_config`` 已带 lru_cache,
    所以进程内只解析一次;专家想热重载请清缓存)。
    """
    return _build_support_map().get(evidence_type, [])


def calculate_support_score(evidence: EvidenceObject, weight: float) -> float:
    """根据 evidence.confidence_hint 与最大 support_strength 计算单条支持分。

    输出 = base_strength * weight,其中 base_strength = confidence_hint *
    max(supports.support_strength)(若 evidence 自带 supports)。
    """
    base_strength = evidence.confidence_hint
    if evidence.supports:
        base_strength *= max(item.support_strength for item in evidence.supports)
    return base_strength * weight


LLM_DELTA_CAP = 0.15  # C (R4): 原 0.4 可单独翻盘 (> 假设间确定性分差); 收紧到 0.15, 让 LLM 只能微调排序/排查方向, 不能单独翻转结论。
STALE_LLM_DELTA_DECAY = 0.5


def _normalise_snapshot(raw) -> tuple[str, ...]:
    if isinstance(raw, (list, tuple, set)):
        return tuple(sorted(str(item) for item in raw if item))
    return ()


def clamp_llm_delta(
    adjustments,
    cap: float = LLM_DELTA_CAP,
    *,
    current_evidence_snapshot=None,
    stale_decay: float = STALE_LLM_DELTA_DECAY,
) -> float:
    """P1: 把 LLM 调分作为独立、限幅的叠加层。

    对 ``score_breakdown['llm_adjustments']`` 里历次 delta 求和并限幅到 [-cap, +cap]。
    这一层**单独叠加在确定性分之上**, 不折进 raw_score —— 避免 (a) delta 经 1-exp(-raw)
    饱和后语义错位, (b) 与确定性 evidence 在同一 raw 里双计。

    额外支持两个审计控制:
    - ``active=false`` / ``reverted_at``: 显式撤销该条 LLM 调分;
    - ``evidence_snapshot`` 与当前 evidence 快照不一致: 说明 deterministic 证据链已刷新,
      对旧 delta 施加衰减,避免早期主观调分长期压过新证据。
    """
    current_snapshot = _normalise_snapshot(current_evidence_snapshot)
    total = 0.0
    for adj in adjustments or []:
        if not isinstance(adj, dict):
            continue
        if adj.get("active") is False or adj.get("reverted_at"):
            continue
        try:
            delta = float(adj.get("delta", 0.0))
        except (TypeError, ValueError, AttributeError):
            continue
        previous_snapshot = _normalise_snapshot(adj.get("evidence_snapshot"))
        if current_snapshot and previous_snapshot and previous_snapshot != current_snapshot:
            delta *= stale_decay
        total += delta
    return max(-cap, min(cap, total))


def revoke_llm_adjustment(adjustments, *, step: int | None = None, reason: str = "") -> list[dict]:
    """返回撤销后的调整列表,供后续管理工具或手工审计回放使用。"""
    updated: list[dict] = []
    for adj in adjustments or []:
        item = dict(adj) if isinstance(adj, dict) else {"raw": adj}
        if step is None or item.get("step") == step:
            item["active"] = False
            if reason:
                item["revoke_reason"] = reason
        updated.append(item)
    return updated


__all__ = [
    "MappingRule",
    "support_rules_for_evidence",
    "calculate_support_score",
    "clamp_llm_delta",
    "revoke_llm_adjustment",
    "LLM_DELTA_CAP",
    "STALE_LLM_DELTA_DECAY",
]
