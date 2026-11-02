"""阶段四：图序列化工具。

把内存中的 EvidenceGraph(blackboard/evidence_graph.py 中的轻量结构)与
阶段 4 引入的 ``EvidenceGraphSnapshot`` schema 互转。

为什么要分两个表示
------------------
- ``blackboard.evidence_graph.EvidenceGraph`` 是阶段 1 的 in-memory 图,使用
  ``edges`` + ``adjacency dict``,适合高频读写。
- ``schemas.evidence_graph_schema.EvidenceGraphSnapshot`` 是阶段 4 的持久化
  版本,适合写入 DB 或通过 API 返回。
"""
from __future__ import annotations

from datetime import datetime, timezone

from blackboard.evidence_graph import Edge, EvidenceGraph
from core.graph_utils import (
    deduplicate_edges,
    deduplicate_nodes,
    evidence_node_id,
    hypothesis_node_id,
    tool_call_node_id,
)
from core.ids import new_edge_id
from schemas.evidence_graph_schema import (
    EvidenceGraphEdge,
    EvidenceGraphNode,
    EvidenceGraphSnapshot,
)


def _new_graph_snapshot_id() -> str:
    """生成图快照 ID(沿用 edge id 前缀作为占位,避免引入新前缀)。"""
    return new_edge_id().replace("EDGE_", "GRAPH_", 1)


def _node_from_token(token: str) -> tuple[str, str]:
    """把 ``evidence:EV1`` / ``hypothesis:foo`` 等 token 解析成 (node_id, node_type)。"""
    if ":" not in token:
        return token, "recommendation"
    prefix, suffix = token.split(":", 1)
    if prefix == "evidence":
        return evidence_node_id(suffix), "evidence"
    if prefix == "hypothesis":
        return hypothesis_node_id(suffix), "hypothesis"
    if prefix == "tool_call":
        return tool_call_node_id(suffix), "tool_call"
    if prefix == "method":
        return f"METHODNODE_{suffix}", "tool_call"
    return token, "recommendation"


def evidence_graph_to_snapshot(
    session_id: str,
    graph: EvidenceGraph,
    *,
    graph_id: str | None = None,
) -> EvidenceGraphSnapshot:
    """把阶段 1 的 in-memory ``EvidenceGraph`` 转换为阶段 4 的 Snapshot。"""

    nodes: list[EvidenceGraphNode] = []
    edges: list[EvidenceGraphEdge] = []

    seen_nodes: set[str] = set()

    def _ensure_node(token: str, label: str | None = None) -> str:
        node_id, node_type = _node_from_token(token)
        if node_id not in seen_nodes:
            nodes.append(
                EvidenceGraphNode(
                    node_id=node_id,
                    node_type=node_type,  # type: ignore[arg-type]
                    label=label or token,
                    payload={"raw_token": token},
                )
            )
            seen_nodes.add(node_id)
        return node_id

    for raw_edge in graph.edges:
        src_id = _ensure_node(raw_edge.src)
        dst_id = _ensure_node(raw_edge.dst)
        edges.append(
            EvidenceGraphEdge(
                edge_id=new_edge_id(),
                source_node_id=src_id,
                target_node_id=dst_id,
                edge_type=raw_edge.relation,  # type: ignore[arg-type]
                weight=float(raw_edge.weight),
                payload={},
            )
        )

    return EvidenceGraphSnapshot(
        graph_id=graph_id or _new_graph_snapshot_id(),
        session_id=session_id,
        nodes=deduplicate_nodes(nodes),
        edges=deduplicate_edges(edges),
        created_at=datetime.now(timezone.utc),
    )


def snapshot_to_evidence_graph(snapshot: EvidenceGraphSnapshot) -> EvidenceGraph:
    """把阶段 4 Snapshot 还原回阶段 1 的 in-memory 图。"""
    graph = EvidenceGraph()
    for edge in snapshot.edges:
        graph.edges.append(
            Edge(
                src=edge.source_node_id,
                dst=edge.target_node_id,
                relation=edge.edge_type,
                weight=edge.weight or 1.0,
            )
        )
        graph._adj[edge.source_node_id].append(graph.edges[-1])  # noqa: SLF001
    return graph
