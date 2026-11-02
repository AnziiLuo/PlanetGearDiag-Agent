from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from schemas._enums import ReportLanguage as Language
from schemas._enums import ReportStatus, ReportType


class ReportCreateRequest(BaseModel):
    session_id: str
    agent_run_id: str | None = None
    report_type: ReportType = "default_diagnosis_report"
    template_name: str | None = None
    language: Language = "zh"
    include_appendix: bool = True
    user_instructions: str | None = None


class ReportRecord(BaseModel):
    report_id: str
    session_id: str
    agent_run_id: str | None = None

    report_type: ReportType
    template_name: str

    title: str
    status: ReportStatus = "draft"
    language: Language = "zh"

    version: int = 1
    parent_report_id: str | None = None

    section_ids: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    validation_result_id: str | None = None
    review_id: str | None = None
    export_ids: list[str] = Field(default_factory=list)

    created_at: datetime
    updated_at: datetime | None = None
    finalized_at: datetime | None = None
