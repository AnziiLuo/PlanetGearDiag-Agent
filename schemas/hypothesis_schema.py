"""阶段一/二/四:假设、证据-假设扁平边、反证记录的核心 schema。

本文件提供 ``EvidenceHypothesisEdge`` —— evidence -> hypothesis 的扁平持久化边,
供 EvidenceGraphRepository 一对一映射到 evidence_graph_edges 表。

通用版的图边(可包含 tool_call / critique / limitation 等节点类型)定义在
``schemas/evidence_graph_schema.py`` 的 ``EvidenceGraphEdge``,供 Snapshot API
与 UI 渲染使用。两者职责互不重叠:

- 本文件 ``EvidenceHypothesisEdge``: 数据库表行(扁平 source_type/source_id/relation)
- evidence_graph_schema ``EvidenceGraphEdge``: 通用图节点边(source_node_id/edge_type)
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from schemas._enums import HypothesisConfidenceLevel as ConfidenceLevel


class HypothesisState(BaseModel):
    """单条假设在某 session 中的当前状态。"""

    hypothesis_id: str
    session_id: str
    name: str
    description: str
    prior: float
    current_score: float
    confidence_level: ConfidenceLevel
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    next_best_questions: list[str] = Field(default_factory=list)
    score_breakdown: dict[str, object] = Field(default_factory=dict)
    status: str = "active"
    created_at: datetime | None = None
    updated_at: datetime | None = None


class EvidenceHypothesisEdge(BaseModel):
    """扁平化的 evidence -> hypothesis 关系边。

    源/目标都是字符串 ID,边类型用 ``relation`` (``supports`` / ``contradicts``)
    表达。一对一映射到 evidence_graph_edges 表,被 EvidenceGraphRepository 使用。
    """

    edge_id: str
    session_id: str
    source_type: str
    source_id: str
    target_type: str
    target_id: str
    relation: str
    weight: float = 0.0
    rationale: str = ""
    created_at: datetime | None = None


class ContradictionRecord(BaseModel):
    """单条反证记录(由 contradiction_detector 产出,持久化对象)。

    一对一映射到 contradictions 表;面向 API 的聚合容器在
    ``schemas/critique_schema.py`` 的 ``ContradictionItem``。
    """

    contradiction_id: str
    session_id: str
    hypothesis_id: str
    evidence_id: str
    rule_name: str
    severity: str
    message: str
    created_at: datetime | None = None


class HypothesisInitializeResponse(BaseModel):
    """``POST /api/hypotheses/{session_id}/initialize`` 响应体。"""

    session_id: str
    initialized_count: int
    hypothesis_ids: list[str] = Field(default_factory=list)


class HypothesisUpdateResponse(BaseModel):
    """``POST /api/hypotheses/{session_id}/update`` 响应体。"""

    session_id: str
    updated_hypothesis_ids: list[str] = Field(default_factory=list)
    contradiction_ids: list[str] = Field(default_factory=list)
    ranked_hypothesis_ids: list[str] = Field(default_factory=list)
