"""阶段四:证据一致性检查器。

如果某个假设的支持证据来自多个不同方法域(spectral / order / envelope / tsa),
就给一个一致性奖励(consistency_bonus)。这个奖励用于 hypothesis_score:

    score = prior + support - refute - missing + consistency_bonus

阶段 4 第一版的实现非常简单:跨 >=2 个方法域 ⇒ 奖励 0.08。
后续可以扩展为"加权方法域 + 多段重复"。
"""
from __future__ import annotations

from schemas.evidence_schema import EvidenceObject


def consistency_bonus_for_hypothesis(hypothesis_name: str, supporting: list[EvidenceObject]) -> float:
    """根据支持 evidence 的方法域多样性返回 consistency_bonus。

    返回 0.08 当且仅当:
    - 支持 evidence 数 >= 2
    - 跨越的方法域数 >= 2(spectral/order/envelope/tsa 任两个组合)
    其余情况返回 0.0。
    """
    if len(supporting) < 2:
        return 0.0
    domains: set[str] = set()
    for evidence in supporting:
        if "order" in evidence.evidence_type:
            domains.add("order")
        elif "envelope" in evidence.evidence_type:
            domains.add("envelope")
        elif "tsa" in evidence.evidence_type or "synchronous" in evidence.evidence_type:
            domains.add("tsa")
        elif (
            "gmf" in evidence.evidence_type
            or "peak" in evidence.evidence_type
            or "psd" in evidence.evidence_type
            or "cepstr" in evidence.evidence_type
            # E4: I&K 顺序相位规则检查作用在 PSD 的 GMF 边带结构上, 属谱域独立信号
            # (与 hypothesis_agent._domain_of 的 fallback=spectral 语义对齐)。
            or "phasing" in evidence.evidence_type
        ):
            domains.add("spectral")
    return 0.08 if len(domains) >= 2 else 0.0
