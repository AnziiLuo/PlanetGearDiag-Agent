"""阶段四：图工具(graph_utils)。

为 EvidenceGraph / EvidenceGraphSnapshot 提供常用的辅助函数:节点 ID 命名、
边查找、子图筛选等。这些函数不依赖任何具体存储后端,既能服务 in-memory
图,也能服务后续切换到 NetworkX / 图数据库时的实现。
"""
from __future__ import annotations

from typing import Iterable

from schemas.evidence_graph_schema import EvidenceGraphEdge, EvidenceGraphNode


def evidence_node_id(evidence_id: str) -> str:
    """统一的 evidence 节点命名:``EVNODE_{evidence_id}``。"""
    return f"EVNODE_{evidence_id}"


def hypothesis_node_id(hypothesis_id: str) -> str:
    """统一的 hypothesis 节点命名:``HYPNODE_{hypothesis_id}``。"""
    return f"HYPNODE_{hypothesis_id}"


def tool_call_node_id(tool_call_id: str) -> str:
    """统一的 tool_call 节点命名:``TCNODE_{tool_call_id}``。"""
    return f"TCNODE_{tool_call_id}"


def critique_node_id(critique_id: str) -> str:
    """统一的 critique 节点命名:``CRITNODE_{critique_id}``。"""
    return f"CRITNODE_{critique_id}"


def filter_edges_by_relation(
    edges: Iterable[EvidenceGraphEdge],
    relation: str,
) -> list[EvidenceGraphEdge]:
    """筛选指定 relation 的边。"""
    return [edge for edge in edges if edge.edge_type == relation]


def neighbors_of(
    node_id: str,
    edges: Iterable[EvidenceGraphEdge],
    direction: str = "out",
) -> list[EvidenceGraphEdge]:
    """获取与某节点相关的边。

    direction:
    - ``out`` : 出边(node_id 是 source)
    - ``in``  : 入边(node_id 是 target)
    - ``both``: 双向
    """
    out: list[EvidenceGraphEdge] = []
    for edge in edges:
        if direction in ("out", "both") and edge.source_node_id == node_id:
            out.append(edge)
        elif direction in ("in", "both") and edge.target_node_id == node_id:
            out.append(edge)
    return out


def deduplicate_nodes(nodes: Iterable[EvidenceGraphNode]) -> list[EvidenceGraphNode]:
    """根据 node_id 去重(保留第一次出现)。"""
    seen: dict[str, EvidenceGraphNode] = {}
    for node in nodes:
        seen.setdefault(node.node_id, node)
    return list(seen.values())


def deduplicate_edges(edges: Iterable[EvidenceGraphEdge]) -> list[EvidenceGraphEdge]:
    """根据 (source, target, edge_type) 三元组去重。"""
    seen: dict[tuple[str, str, str], EvidenceGraphEdge] = {}
    for edge in edges:
        key = (edge.source_node_id, edge.target_node_id, edge.edge_type)
        seen.setdefault(key, edge)
    return list(seen.values())
