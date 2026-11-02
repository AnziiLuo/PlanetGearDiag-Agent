from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


ReportSectionType = Literal[
    "executive_summary",
    "task_and_data",
    "asset_and_context",
    "data_quality",
    "theoretical_reference",
    "analysis_process",
    "reasoning_timeline",
    "key_evidence",
    "hypothesis_assessment",
    # 方案 B (故障可解释性证据链.md §2.3): 按假设纵切的证据链矩阵。
    "hypothesis_evidence_matrix",
    "critique_and_alternatives",
    "knowledge_grounding",
    "conclusion",
    "recommendations",
    "limitations",
    "appendix_tool_trace",
    "appendix_peak_tables",
    "appendix_artifacts",
    "appendix_citations",
    "custom",
]


SectionStatus = Literal["draft", "reviewed", "approved", "needs_revision"]


class ReportSection(BaseModel):
    section_id: str
    report_id: str
    section_type: ReportSectionType

    title: str
    order_index: int

    content_markdown: str = ""
    content_json: dict[str, object] = Field(default_factory=dict)

    linked_claim_ids: list[str] = Field(default_factory=list)
    linked_evidence_ids: list[str] = Field(default_factory=list)
    linked_artifact_ids: list[str] = Field(default_factory=list)
    linked_citation_ids: list[str] = Field(default_factory=list)

    status: SectionStatus = "draft"

    created_at: datetime
    updated_at: datetime | None = None
