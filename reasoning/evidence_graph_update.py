"""阶段四:证据图边构造器。

把单条 EvidenceObject 转换为若干 EvidenceHypothesisEdge,边可能有两种关系:
- ``supports`` : evidence -> hypothesis 的支持边
- ``contradicts``: evidence -> hypothesis 的反驳边

edge 的写入由 ``EvidenceGraphRepository.replace_for_evidence`` 完成,本模块
只负责"语义构造",不直接写库,便于在测试中复用。
"""
from __future__ import annotations

from core.ids import new_edge_id
from schemas.evidence_schema import EvidenceObject
from schemas.hypothesis_schema import EvidenceHypothesisEdge, HypothesisState


def build_edges_for_evidence(
    session_id: str,
    evidence: EvidenceObject,
    hypotheses: dict[str, HypothesisState],
    support_map: dict[str, list[tuple[str, float, str]]],
    contradiction_map: dict[str, list[tuple[str, float, str]]],
) -> list[EvidenceHypothesisEdge]:
    """为单条 evidence 构造 supports / contradicts 边。

    - ``hypotheses``        : 当前会话所有假设(按 name 索引),用于把 name 映射到 hypothesis_id
    - ``support_map``       : evidence_type -> [(hypothesis_name, weight, rationale)]
    - ``contradiction_map`` : evidence_type -> [(hypothesis_name, weight, rationale)] (反驳)

    若 evidence_type 命中的某个 hypothesis_name 在 hypotheses 中没有对应记录,
    则跳过该条规则(不会产生悬空 edge)。
    """
    edges: list[EvidenceHypothesisEdge] = []
    for hypothesis_name, weight, rationale in support_map.get(evidence.evidence_type, []):
        hypothesis = hypotheses.get(hypothesis_name)
        if hypothesis is None:
            continue
        edges.append(
            EvidenceHypothesisEdge(
                edge_id=new_edge_id(),
                session_id=session_id,
                source_type="evidence",
                source_id=evidence.evidence_id,
                target_type="hypothesis",
                target_id=hypothesis.hypothesis_id,
                relation="supports",
                weight=weight,
                rationale=rationale,
            )
        )
    for hypothesis_name, weight, rationale in contradiction_map.get(evidence.evidence_type, []):
        hypothesis = hypotheses.get(hypothesis_name)
        if hypothesis is None:
            continue
        edges.append(
            EvidenceHypothesisEdge(
                edge_id=new_edge_id(),
                session_id=session_id,
                source_type="evidence",
                source_id=evidence.evidence_id,
                target_type="hypothesis",
                target_id=hypothesis.hypothesis_id,
                relation="contradicts",
                weight=weight,
                rationale=rationale,
            )
        )
    return edges
