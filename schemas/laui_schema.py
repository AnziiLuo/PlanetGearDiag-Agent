from __future__ import annotations

from pydantic import BaseModel, Field


class LAUIState(BaseModel):
    session_id: str
    agent_run_id: str | None = None
    report_id: str | None = None

    dashboard_title: str
    active_panel: str = "summary"

    asset_summary: dict[str, object] = Field(default_factory=dict)
    data_quality_summary: dict[str, object] = Field(default_factory=dict)
    theoretical_reference_summary: dict[str, object] = Field(default_factory=dict)

    top_hypotheses: list[dict[str, object]] = Field(default_factory=list)
    key_evidence: list[dict[str, object]] = Field(default_factory=list)
    critique_summary: dict[str, object] = Field(default_factory=dict)
    rag_claim_summary: list[dict[str, object]] = Field(default_factory=list)
    tool_trace_summary: list[dict[str, object]] = Field(default_factory=list)
    report_summary: dict[str, object] = Field(default_factory=dict)
    contradictions: list[dict[str, object]] = Field(default_factory=list)

    warnings: list[str] = Field(default_factory=list)
