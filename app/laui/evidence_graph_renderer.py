from __future__ import annotations

from typing import Any


def render_evidence_graph_summary(
    evidence: list[dict[str, Any]] | None,
    edges: list[dict[str, Any]] | None,
    max_items: int = 12,
) -> dict[str, Any]:
    """Build a JSON-serialisable summary the UI can render as a graph.

    Returns nodes and edges trimmed down to the most-referenced subset so the
    LAUI does not need to materialise the full graph for large sessions.
    """
    nodes: list[dict[str, Any]] = []
    if evidence:
        for ev in evidence[:max_items]:
            if not ev:
                continue
            nodes.append(
                {
                    "id": ev.get("evidence_id"),
                    "type": ev.get("evidence_type"),
                    "method": ev.get("method"),
                    "supports": ev.get("supports") or [],
                    "refutes": ev.get("refutes") or [],
                }
            )
    edge_summaries: list[dict[str, Any]] = []
    for edge in (edges or [])[: max_items * 2]:
        if not edge:
            continue
        edge_summaries.append(
            {
                "source": edge.get("source_id"),
                "target": edge.get("target_id"),
                "relation": edge.get("relation"),
                "weight": edge.get("weight"),
            }
        )
    return {"nodes": nodes, "edges": edge_summaries}
