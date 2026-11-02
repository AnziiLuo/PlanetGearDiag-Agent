from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.orm import Session

from db.repositories.agent_run_repository import AgentRunRepository
from db.repositories.artifact_repository import ArtifactRepository
from db.repositories.contradiction_repository import ContradictionRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.quality_report_repository import QualityReportRepository
from db.repositories.rag_claim_repository import RAGClaimRepository
from db.repositories.report_repository import ReportRepository
from db.repositories.session_repository import SessionRepository
from db.repositories.theoretical_reference_repository import TheoreticalReferenceRepository
from db.repositories.tool_call_repository import ToolCallRepository
from schemas.laui_schema import LAUIState

from app.laui.evidence_graph_renderer import render_evidence_graph_summary
from app.laui.hypothesis_board_renderer import render_hypothesis_board
from app.laui.tool_trace_renderer import render_tool_trace


def _load_laui_config(path: str | Path = "configs/laui.yaml") -> dict[str, Any]:
    try:
        with Path(path).open("r", encoding="utf-8") as f:
            return yaml.safe_load(f).get("laui", {})
    except FileNotFoundError:
        return {}


def _to_dict(item: Any) -> Any:
    if item is None:
        return None
    if hasattr(item, "model_dump"):
        return item.model_dump(mode="json")
    return item


class LAUIStateBuilder:
    """Aggregate the current diagnostic state into a single LAUIState payload."""

    def __init__(self, db: Session, config: dict[str, Any] | None = None) -> None:
        self.db = db
        self.config = config or _load_laui_config()
        self.session_repo = SessionRepository(db)
        self.report_repo = ReportRepository(db)
        self.hypothesis_repo = HypothesisRepository(db)
        self.evidence_repo = EvidenceRepository(db)
        self.contradiction_repo = ContradictionRepository(db)
        self.rag_claim_repo = RAGClaimRepository(db)
        self.tool_call_repo = ToolCallRepository(db)
        self.theoretical_reference_repo = TheoreticalReferenceRepository(db)
        self.quality_report_repo = QualityReportRepository(db)
        self.artifact_repo = ArtifactRepository(db)
        self.agent_run_repo = AgentRunRepository(db)

    def build(
        self,
        session_id: str,
        agent_run_id: str | None = None,
        report_id: str | None = None,
    ) -> LAUIState:
        session = self.session_repo.get(session_id)
        if session is None:
            raise ValueError(f"session {session_id} not found")

        top_k = int(self.config.get("top_hypotheses_count", 5))
        evidence_top_k = int(self.config.get("top_evidence_count", 10))
        tool_top_k = int(self.config.get("recent_tool_calls_count", 20))

        hypotheses = self.hypothesis_repo.list_by_session(session_id)
        top_hypotheses = sorted(hypotheses, key=lambda h: h.current_score, reverse=True)[:top_k]
        evidence = self.evidence_repo.list_by_session(session_id)
        contradictions = self.contradiction_repo.list_by_session(session_id)
        rag_claims = self.rag_claim_repo.list_by_session(session_id)
        tool_calls = self.tool_call_repo.list_by_session(session_id)
        reference = self.theoretical_reference_repo.get_by_session(session_id)
        qualities = self.quality_report_repo.get_by_session(session_id)

        report_summary: dict[str, Any] = {}
        if report_id:
            report = self.report_repo.get(report_id)
            if report:
                report_summary = {
                    "report_id": report.report_id,
                    "status": report.status,
                    "version": report.version,
                    "title": report.title,
                }

        warnings: list[str] = []
        if not top_hypotheses:
            warnings.append("尚未生成假设。")
        if any((c.severity or "").lower() == "high" for c in contradictions):
            warnings.append("存在 high severity 反证，请重点审视。")

        evidence_dicts = [e.model_dump(mode="json") for e in evidence]
        return LAUIState(
            session_id=session_id,
            agent_run_id=agent_run_id,
            report_id=report_id,
            dashboard_title=f"诊断会话 {session_id}",
            active_panel=self.config.get("default_panel", "summary"),
            asset_summary={"asset_id": session.asset_id},
            data_quality_summary={"quality_reports": [q.model_dump(mode="json") for q in qualities]},
            theoretical_reference_summary=_to_dict(reference) or {},
            top_hypotheses=render_hypothesis_board([h.model_dump(mode="json") for h in top_hypotheses]),
            key_evidence=evidence_dicts[:evidence_top_k],
            critique_summary=render_evidence_graph_summary(evidence_dicts, []),
            rag_claim_summary=[c.model_dump(mode="json") for c in rag_claims[:evidence_top_k]],
            tool_trace_summary=render_tool_trace([t.model_dump(mode="json") for t in tool_calls], max_items=tool_top_k),
            report_summary=report_summary,
            contradictions=[c.model_dump(mode="json") for c in contradictions],
            warnings=warnings,
        )
