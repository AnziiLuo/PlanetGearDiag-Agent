"""阶段四：证据图独立路由 (``/api/evidence-graph``).

routes_hypotheses 已经提供了 ``/api/hypotheses/{session_id}/graph``,
本路由把"证据图"作为顶层资源单独暴露,与 routes_critique / routes_reasoning
一起构成阶段 4 的 reasoning 入口。

提供的端点:
- ``POST /api/evidence-graph/{session_id}/update``  : 重新构建证据图(增量)
- ``GET  /api/evidence-graph/{session_id}``         : 列出图全部边
- ``GET  /api/evidence-graph/{session_id}/snapshot``: 转换为 EvidenceGraphSnapshot

阶段 5 PR 5.1：``update`` POST 端点通过 ``@audit`` 装饰器写 ``audit_logs``。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from agents.hypothesis_agent import HypothesisAgent
from app._audit_decorator import audit
from app.dependencies import db_dep
from db.repositories.blackboard_repository import BlackboardRepository
from db.repositories.evidence_graph_repository import EvidenceGraphRepository
from db.repositories.evidence_repository import EvidenceRepository
from blackboard.evidence_graph import build_graph
from blackboard.graph_serialization import evidence_graph_to_snapshot

router = APIRouter(prefix="/api/evidence-graph", tags=["evidence_graph"])


@router.post("/{session_id}/update")
@audit("evidence_graph_updated", payload_keys=["session_id"])
def update_evidence_graph(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    """根据 blackboard.evidence_ids 重新构建证据图。"""
    blackboard = BlackboardRepository(db).get(session_id)
    if blackboard is None:
        return {"session_id": session_id, "node_count": 0, "edge_count": 0}
    HypothesisAgent(db).update_from_new_evidence(
        session_id=session_id,
        evidence_ids=list(blackboard.evidence_ids),
    )
    edges = EvidenceGraphRepository(db).list_by_session(session_id)
    return {
        "session_id": session_id,
        "edge_count": len(edges),
        "edges": [edge.model_dump(mode="json") for edge in edges],
    }


@router.get("/{session_id}")
def list_evidence_graph(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    """直接列出当前会话证据图的全部边。"""
    edges = EvidenceGraphRepository(db).list_by_session(session_id)
    return {"session_id": session_id, "edges": [edge.model_dump(mode="json") for edge in edges]}


@router.get("/{session_id}/snapshot")
def evidence_graph_snapshot(session_id: str, db: Session = Depends(db_dep)) -> dict[str, object]:
    """把内存图转成阶段 4 的 EvidenceGraphSnapshot,便于前端直接渲染。"""
    evidences = EvidenceRepository(db).list_by_session(session_id)
    in_memory = build_graph(evidences)
    snapshot = evidence_graph_to_snapshot(session_id, in_memory)
    return snapshot.model_dump(mode="json")
