from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from core.ids import new_report_claim_id, new_report_id, new_report_section_id
from db.repositories.report_audit_repository import ReportAuditRepository
from db.repositories.report_claim_repository import ReportClaimRepository
from db.repositories.report_repository import ReportRepository
from db.repositories.report_section_repository import ReportSectionRepository
from schemas.report_claim_schema import ReportClaim
from schemas.report_schema import ReportRecord
from schemas.report_section_schema import ReportSection


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ReportVersioning:
    """Create a new revision branching off an existing report."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.report_repo = ReportRepository(db)
        self.section_repo = ReportSectionRepository(db)
        self.claim_repo = ReportClaimRepository(db)
        self.audit_repo = ReportAuditRepository(db)

    def create_new_version(
        self,
        report_id: str,
        edited_sections: list[ReportSection] | None = None,
        editor: str | None = None,
        edit_reason: str | None = None,
    ) -> ReportRecord:
        original = self.report_repo.get(report_id)
        if original is None:
            raise ValueError(f"report {report_id} not found")

        new_report = original.model_copy(deep=True)
        new_report.report_id = new_report_id()
        new_report.parent_report_id = original.report_id
        new_report.version = original.version + 1
        new_report.status = "draft"
        new_report.created_at = _utcnow_naive()
        new_report.updated_at = None
        new_report.finalized_at = None
        new_report.section_ids = []
        new_report.claim_ids = []
        new_report.export_ids = []
        new_report.validation_result_id = None
        new_report.review_id = None

        # Clone sections — either the edited set, or the existing sections.
        existing_sections = self.section_repo.list_by_report(original.report_id)
        existing_claims = self.claim_repo.list_by_report(original.report_id)
        old_to_new_section_id: dict[str, str] = {}
        new_sections: list[ReportSection] = []
        if edited_sections:
            edited_by_type = {s.section_type: s for s in edited_sections}
            for old_section in existing_sections:
                replacement = edited_by_type.get(old_section.section_type, old_section)
                clone = replacement.model_copy(deep=True)
                old_to_new_section_id[old_section.section_id] = new_report_section_id()
                clone.section_id = old_to_new_section_id[old_section.section_id]
                clone.report_id = new_report.report_id
                clone.created_at = _utcnow_naive()
                clone.updated_at = None
                # If the section was actually replaced by an edited copy, the
                # new version's section must drop back to "draft" so it can be
                # re-validated. Untouched sections keep their original status.
                was_edited = replacement is not old_section
                clone.status = "draft" if was_edited else old_section.status
                new_sections.append(clone)
        else:
            for old_section in existing_sections:
                clone = old_section.model_copy(deep=True)
                old_to_new_section_id[old_section.section_id] = new_report_section_id()
                clone.section_id = old_to_new_section_id[old_section.section_id]
                clone.report_id = new_report.report_id
                clone.created_at = _utcnow_naive()
                clone.updated_at = None
                new_sections.append(clone)

        new_claims: list[ReportClaim] = []
        for old_claim in existing_claims:
            clone = old_claim.model_copy(deep=True)
            clone.claim_id = new_report_claim_id()
            clone.report_id = new_report.report_id
            if old_claim.section_id is not None:
                clone.section_id = old_to_new_section_id.get(old_claim.section_id)
            clone.created_at = _utcnow_naive()
            clone.updated_at = None
            clone.validation_status = "unchecked"
            clone.validation_messages = []
            new_claims.append(clone)

        self.report_repo.create(new_report)
        if new_sections:
            self.section_repo.create_many(new_sections)
            new_report.section_ids = [s.section_id for s in new_sections]
        if new_claims:
            self.claim_repo.create_many(new_claims)
            new_report.claim_ids = [c.claim_id for c in new_claims]
        if new_sections or new_claims:
            self.report_repo.update(new_report)

        self.audit_repo.log_event(
            event_type="report_new_version_created",
            actor=editor,
            report_id=new_report.report_id,
            payload={
                "parent_report_id": original.report_id,
                "version": new_report.version,
                "edit_reason": edit_reason,
            },
        )
        return new_report
