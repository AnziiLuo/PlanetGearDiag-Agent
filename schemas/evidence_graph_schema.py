"""阶段四：证据图 schema。

定义证据图节点、边、快照三类对象。证据图把阶段 2/3 产出的 EvidenceObject、
ToolCall、Hypothesis、Limitation、Critique 等节点用 supports / refutes /
depends_on / produced_by / contradicts 等边连起来,使阶段 5 的 LLM Planner
可以围绕图结构做 next-best-action 决策。

设计要点
--------
1. 节点类型 ``GraphNodeType`` 与边类型 ``GraphEdgeType`` 都是 ``Literal``,
   保证序列化时能被 Pydantic 校验。
2. Snapshot 允许多版本,便于审计与回放;graph_id 唯一标识一次快照。
3. ``EvidenceGraphEdge`` 是通用边(节点 ID + edge_type),供 Snapshot API 与
   UI 渲染使用。仅关心 evidence -> hypothesis 的扁平持久化边在
   ``schemas/hypothesis_schema.EvidenceHypothesisEdge``,两者职责互不重叠。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

# 节点类型集合(覆盖阶段 2/3/4 所有结构化对象)
GraphNodeType = Literal[
    "asset",
    "signal",
    "segment",
    "tool_call",
    "analysis_result",
    "evidence",
    "hypothesis",
    "assumption",
    "limitation",
    "alternative_cause",
    "critique",
    "literature_claim",
    "recommendation",
]

# 边类型集合(描述节点之间的语义关系)
GraphEdgeType = Literal[
    "produced_by",
    "derived_from",
    "supports",
    "refutes",
    "depends_on",
    "contradicts",
    "suggests_followup",
    "grounded_by",
    "explains",
    "alternative_to",
]


class EvidenceGraphNode(BaseModel):
    """证据图节点。``payload`` 用 dict 存原始对象副本,便于前端渲染时直接展开。"""

    node_id: str
    node_type: GraphNodeType
    label: str
    payload: dict[str, Any] = Field(default_factory=dict)


class EvidenceGraphEdge(BaseModel):
    """证据图边。``weight`` 取 [0, 1],对应 support/refute strength。"""

    edge_id: str
    source_node_id: str
    target_node_id: str
    edge_type: GraphEdgeType
    weight: float | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class EvidenceGraphSnapshot(BaseModel):
    """证据图快照,作为持久化与 API 交换的统一单元。"""

    graph_id: str
    session_id: str
    nodes: list[EvidenceGraphNode] = Field(default_factory=list)
    edges: list[EvidenceGraphEdge] = Field(default_factory=list)
    created_at: datetime | None = None
