from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


ValidationSeverity = Literal["low", "medium", "high"]
ValidationStatus = Literal["passed", "passed_with_warnings", "failed"]


class ReportValidationIssue(BaseModel):
    issue_id: str
    rule_name: str
    severity: ValidationSeverity
    message: str

    section_id: str | None = None
    claim_id: str | None = None
    related_evidence_ids: list[str] = Field(default_factory=list)
    related_citation_ids: list[str] = Field(default_factory=list)

    suggested_fix: str | None = None
    blocking_finalization: bool = False


class ReportValidationResult(BaseModel):
    validation_result_id: str
    report_id: str

    status: ValidationStatus
    issue_count: int = 0
    high_issue_count: int = 0
    medium_issue_count: int = 0
    low_issue_count: int = 0

    issues: list[ReportValidationIssue] = Field(default_factory=list)

    faithfulness_score: float | None = None
    citation_coverage_score: float | None = None
    evidence_coverage_score: float | None = None
    confidence_language_score: float | None = None

    created_at: datetime
