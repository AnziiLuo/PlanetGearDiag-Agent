"""阶段四:假设路由(``/api/hypotheses``)。

提供四个端点,涵盖"初始化 → 增量更新 → 列表/排序 → 图查询/反证查询":

| Endpoint                                              | 说明                                       |
| ----------------------------------------------------- | ------------------------------------------ |
| POST /api/hypotheses/{session_id}/initialize          | 初始化 12 个候选假设                       |
| POST /api/hypotheses/{session_id}/update              | 用 blackboard.evidence_ids 重新评分        |
| GET  /api/hypotheses/{session_id}                     | 按 score 降序列出全部假设                  |
| GET  /api/hypotheses/{session_id}/graph               | 列出全部 evidence -> hypothesis 边         |
| GET  /api/hypotheses/{session_id}/contradictions      | 列出全部 ContradictionRecord               |

阶段五 LLM Planner 默认调用 ``POST /api/reasoning/{session_id}/update``
(见 routes_reasoning.py),它内部包含 update_from_new_evidence + critique +
next_question_generator。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from agents.hypothesis_agent import HypothesisAgent
from app.dependencies import db_dep
from db.repositories.contradiction_repository import ContradictionRepository
from db.repositories.evidence_graph_repository import EvidenceGraphRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from reasoning.hypothesis_evidence_map import build_hypothesis_evidence_map
from reasoning.localization import Language, localize_system_payload
from schemas.hypothesis_schema import HypothesisInitializeResponse, HypothesisUpdateResponse

router = APIRouter(prefix="/api/hypotheses", tags=["hypotheses"])


@router.post("/{session_id}/initialize", response_model=HypothesisInitializeResponse)
def initialize_hypotheses(session_id: str, db: Session = Depends(db_dep)) -> HypothesisInitializeResponse:
    """初始化 12 个候选假设(幂等:已存在则直接返回)。"""
    return HypothesisAgent(db).initialize_session(session_id)


@router.post("/{session_id}/update", response_model=HypothesisUpdateResponse)
def update_hypotheses(session_id: str, db: Session = Depends(db_dep)) -> HypothesisUpdateResponse:
    """根据 blackboard.evidence_ids 重新评分并更新假设板。"""
    blackboard = HypothesisAgent(db).blackboard_manager.repo.get(session_id)
    if blackboard is None:
        raise HTTPException(status_code=404, detail="blackboard not found")
    return HypothesisAgent(db).update_from_new_evidence(session_id=session_id, evidence_ids=blackboard.evidence_ids)


@router.get("/{session_id}")
def list_hypotheses(session_id: str, db: Session = Depends(db_dep), language: Language = "zh") -> dict[str, object]:
    """按 current_score 降序列出全部假设。"""
    items = sorted(HypothesisRepository(db).list_by_session(session_id), key=lambda item: item.current_score, reverse=True)
    return localize_system_payload({"hypotheses": [item.model_dump(mode="json") for item in items]}, language)


@router.get("/{session_id}/graph")
def get_evidence_graph(session_id: str, db: Session = Depends(db_dep), language: Language = "zh") -> dict[str, object]:
    """列出该会话的全部 evidence -> hypothesis 边(扁平化版本)。"""
    items = EvidenceGraphRepository(db).list_by_session(session_id)
    return localize_system_payload({"edges": [item.model_dump(mode="json") for item in items]}, language)


@router.get("/{session_id}/evidence-map")
def get_evidence_map(session_id: str, db: Session = Depends(db_dep), language: Language = "zh") -> dict[str, object]:
    """按假设纵切的证据链视图（故障可解释性证据链.md 方案 A 数据源）。

    每假设: 分数分解 + 审计徽章 + 支持/反证证据卡（边强度与 mapper 路由理由）。
    前端 EvidenceChainPanel 与报告 hypothesis_evidence_matrix 小节共用同一口径
    （reasoning.hypothesis_evidence_map）。
    """
    return localize_system_payload(build_hypothesis_evidence_map(db, session_id), language)


@router.get("/{session_id}/contradictions")
def get_contradictions(session_id: str, db: Session = Depends(db_dep), language: Language = "zh") -> dict[str, object]:
    """列出该会话的全部 ContradictionRecord。"""
    items = ContradictionRepository(db).list_by_session(session_id)
    return localize_system_payload({"contradictions": [item.model_dump(mode="json") for item in items]}, language)
