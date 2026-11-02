"""Evidence Graph 的阶段 1 极简实现。

阶段 1 不需要图数据库。我们用 ``dict + adjacency list`` 把 EvidenceObject 之间
的 *支持 / 反驳 / 相关* 关系结构化出来。后续阶段（4 之后）切到 NetworkX 或独立
graph store 时，调用方接口保持不变。

节点类型：
* ``evidence:{evidence_id}``
* ``hypothesis:{name}``
* ``tool_call:{tool_call_id}``

边类型：``supports`` / ``refutes`` / ``produced_by`` / ``related_to``。
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Iterable

from schemas.evidence_schema import EvidenceObject


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    relation: str
    weight: float = 1.0


@dataclass
class EvidenceGraph:
    """In-memory graph for stage 1 evidence linkage."""

    edges: list[Edge] = field(default_factory=list)
    _adj: dict[str, list[Edge]] = field(default_factory=lambda: defaultdict(list))

    # --- 写 ---
    def add_evidence(self, evidence: EvidenceObject) -> None:
        """把一条 EvidenceObject 拆成 supports / refutes / produced_by 等多条边。"""
        ev_node = f"evidence:{evidence.evidence_id}"
        if evidence.method:
            self._add_edge(ev_node, f"method:{evidence.method}", "produced_by")
        for support in evidence.supports:
            self._add_edge(
                ev_node,
                f"hypothesis:{support.hypothesis}",
                "supports",
                weight=float(support.support_strength),
            )
        for refute in evidence.refutes:
            self._add_edge(
                ev_node,
                f"hypothesis:{refute.hypothesis}",
                "refutes",
                weight=float(refute.support_strength),
            )

    def link_tool_call(self, evidence_id: str, tool_call_id: str) -> None:
        """记录该 evidence 是哪个 tool call 产生的。"""
        self._add_edge(
            f"tool_call:{tool_call_id}",
            f"evidence:{evidence_id}",
            "produced_by",
        )

    # --- 读 ---
    def neighbors(self, node: str, relation: str | None = None) -> list[Edge]:
        edges = self._adj.get(node, [])
        if relation is None:
            return list(edges)
        return [e for e in edges if e.relation == relation]

    def evidences_supporting(self, hypothesis: str) -> list[Edge]:
        target = f"hypothesis:{hypothesis}"
        return [e for e in self.edges if e.relation == "supports" and e.dst == target]

    def evidences_refuting(self, hypothesis: str) -> list[Edge]:
        target = f"hypothesis:{hypothesis}"
        return [e for e in self.edges if e.relation == "refutes" and e.dst == target]

    def to_dict(self) -> dict[str, list[dict[str, object]]]:
        """JSON 兼容序列化，便于写入 ``BlackboardSnapshotModel.state_json``。"""
        return {
            "edges": [
                {
                    "src": e.src,
                    "dst": e.dst,
                    "relation": e.relation,
                    "weight": e.weight,
                }
                for e in self.edges
            ]
        }

    # --- internals ---
    def _add_edge(self, src: str, dst: str, relation: str, *, weight: float = 1.0) -> None:
        edge = Edge(src=src, dst=dst, relation=relation, weight=weight)
        self.edges.append(edge)
        self._adj[src].append(edge)


def build_graph(evidence_objects: Iterable[EvidenceObject]) -> EvidenceGraph:
    """从一组 EvidenceObject 构造 graph。"""
    graph = EvidenceGraph()
    for ev in evidence_objects:
        graph.add_evidence(ev)
    return graph
