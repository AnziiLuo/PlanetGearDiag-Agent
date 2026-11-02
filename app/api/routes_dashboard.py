"""阶段 8：评估仪表板路由（``/dashboard``）。

立场：
- 聚合多次 evaluation_run 的 metric 结果；
- 提供按 model / dataset / config 切片的视图；
- UI 主页面 streamlit_app 通过本路由获取概览。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from db.repositories.contradiction_repository import ContradictionRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.rag_claim_repository import RAGClaimRepository
from db.repositories.report_repository import ReportRepository
from schemas.dashboard_schema import DashboardCard, DashboardSnapshot


router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/session/{session_id}")
def dashboard_for_session(session_id: str, db: Session = Depends(db_dep)) -> dict:
    hypotheses = HypothesisRepository(db).list_by_session(session_id)
    evidence = EvidenceRepository(db).list_by_session(session_id)
    rag_claims = RAGClaimRepository(db).list_by_session(session_id)
    contradictions = ContradictionRepository(db).list_by_session(session_id)
    reports = ReportRepository(db).list_by_session(session_id)

    cards: list[DashboardCard] = []
    cards.append(
        DashboardCard(
            title="假设数量",
            body=f"当前共有 {len(hypotheses)} 个候选假设。",
        )
    )
    cards.append(
        DashboardCard(
            title="证据数量",
            body=f"已收集 {len(evidence)} 条证据。",
        )
    )
    cards.append(
        DashboardCard(
            title="RAG Claim",
            body=f"RAGClaim 共 {len(rag_claims)} 条。",
        )
    )
    cards.append(
        DashboardCard(
            title="反证记录",
            body=f"反证记录 {len(contradictions)} 条。",
            severity="high" if any((c.severity or "").lower() == "high" for c in contradictions) else "low",
        )
    )
    cards.append(
        DashboardCard(
            title="报告",
            body=f"已有报告 {len(reports)} 份；最新状态：{reports[0].status if reports else '尚未生成'}。",
        )
    )
    return DashboardSnapshot(
        session_id=session_id,
        report_id=reports[0].report_id if reports else None,
        cards=cards,
        latest_warnings=[c.message for c in contradictions if (c.severity or "").lower() == "high"][:5],
    ).model_dump(mode="json")
