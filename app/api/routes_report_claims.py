"""阶段 7：报告 claim 路由（``/reports/{id}/claims``）。

立场：
- 报告中每条 claim 必须 grounded 到 evidence + 文献；
- 阶段 7 ClaimGroundingAgent 通过本路由维护 claim ↔ evidence 关联。
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from db.repositories.report_audit_repository import ReportAuditRepository
from db.repositories.report_claim_repository import ReportClaimRepository
from db.repositories.report_repository import ReportRepository
from db.repositories.report_section_repository import ReportSectionRepository
from report.citation_linker import CitationLinker
from report.evidence_linker import EvidenceLinker
from report.report_validator import ReportValidator


router = APIRouter(prefix="/api/report-claims", tags=["report-claims"])


class ClaimPatchPayload(BaseModel):
    claim_text: str | None = None
    claim_strength: str | None = None
    confidence_level: str | None = None
    support_score: float | None = None
    is_user_edited: bool | None = None
    editor: str | None = None
    edit_reason: str | None = None
    validation_status: str | None = None


class ClaimGroundPayload(BaseModel):
    context: dict = Field(default_factory=dict)
    editor: str | None = None


class ClaimValidatePayload(BaseModel):
    context: dict = Field(default_factory=dict)
    human_review_approved: bool = False


@router.get("/{claim_id}")
def get_claim(claim_id: str, db: Session = Depends(db_dep)) -> dict:
    claim = ReportClaimRepository(db).get(claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="claim not found")
    return claim.model_dump(mode="json")


@router.patch("/{claim_id}")
def patch_claim(claim_id: str, payload: ClaimPatchPayload, db: Session = Depends(db_dep)) -> dict:
    repo = ReportClaimRepository(db)
    claim = repo.get(claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="claim not found")

    if payload.claim_text is not None:
        claim.claim_text = payload.claim_text
    if payload.claim_strength is not None:
        claim.claim_strength = payload.claim_strength  # type: ignore[assignment]
    if payload.confidence_level is not None:
        claim.confidence_level = payload.confidence_level
    if payload.support_score is not None:
        claim.support_score = payload.support_score
    if payload.is_user_edited is not None:
        claim.is_user_edited = payload.is_user_edited
    if payload.validation_status is not None:
        claim.validation_status = payload.validation_status  # type: ignore[assignment]
    claim.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    if payload.claim_text is not None or payload.is_user_edited is True:
        claim.validation_status = "unchecked"
        claim.validation_messages = []

    saved = repo.update(claim)

    # Manual claim edits reset the report back to a revalidation state.
    report_repo = ReportRepository(db)
    report = report_repo.get(saved.report_id)
    if report is not None:
        report.status = "draft"
        report.validation_result_id = None
        report.review_id = None
        report.updated_at = saved.updated_at
        report_repo.update(report)

    ReportAuditRepository(db).log_event(
        event_type="claim_edited",
        actor=payload.editor,
        report_id=saved.report_id,
        payload={"claim_id": saved.claim_id, "edit_reason": payload.edit_reason},
    )
    return saved.model_dump(mode="json")


@router.post("/{claim_id}/ground")
def ground_claim(
    claim_id: str,
    payload: ClaimGroundPayload,
    db: Session = Depends(db_dep),
) -> dict:
    repo = ReportClaimRepository(db)
    claim = repo.get(claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="claim not found")

    context = payload.context or {}
    grounded = EvidenceLinker().link_claim(claim, context)
    grounded = CitationLinker().link_claim(grounded, context)
    grounded.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    saved = repo.update(grounded)

    ReportAuditRepository(db).log_event(
        event_type="claim_grounded",
        actor=payload.editor,
        report_id=saved.report_id,
        payload={
            "claim_id": saved.claim_id,
            "linked_evidence_ids": saved.linked_evidence_ids,
            "linked_citation_ids": saved.linked_citation_ids,
        },
    )
    return saved.model_dump(mode="json")


@router.post("/{claim_id}/validate")
def validate_claim(
    claim_id: str,
    payload: ClaimValidatePayload,
    db: Session = Depends(db_dep),
) -> dict:
    repo = ReportClaimRepository(db)
    claim = repo.get(claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="claim not found")

    report = ReportRepository(db).get(claim.report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="report not found")
    sections = ReportSectionRepository(db).list_by_report(report.report_id)
    result = ReportValidator().validate(
        report=report,
        sections=sections,
        claims=[claim],
        context=payload.context or {},
        human_review_approved=payload.human_review_approved,
    )

    claim.validation_status = "supported" if result.status == "passed" else "unsupported"
    claim.validation_messages = [i.message for i in result.issues if i.claim_id in (None, claim.claim_id)]
    claim.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    saved = repo.update(claim)
    return {
        "claim": saved.model_dump(mode="json"),
        "validation": result.model_dump(mode="json"),
    }
