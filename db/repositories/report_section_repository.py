from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ReportSectionModel
from schemas.report_section_schema import ReportSection


class ReportSectionRepository:
    def __init__(self, db: Session):
        self.db = db

    def _payload(self, section: ReportSection) -> dict:
        return {
            "report_id": section.report_id,
            "section_type": section.section_type,
            "title": section.title,
            "order_index": section.order_index,
            "content_markdown": section.content_markdown,
            "content_json": dict(section.content_json),
            "linked_claim_ids": list(section.linked_claim_ids),
            "linked_evidence_ids": list(section.linked_evidence_ids),
            "linked_artifact_ids": list(section.linked_artifact_ids),
            "linked_citation_ids": list(section.linked_citation_ids),
            "status": section.status,
            "created_at": section.created_at,
            "updated_at": section.updated_at,
        }

    def create(self, section: ReportSection) -> ReportSection:
        model = ReportSectionModel(section_id=section.section_id, **self._payload(section))
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def create_many(self, sections: list[ReportSection]) -> list[ReportSection]:
        if not sections:
            return []
        models = [
            ReportSectionModel(section_id=s.section_id, **self._payload(s)) for s in sections
        ]
        self.db.add_all(models)
        self.db.commit()
        for m in models:
            self.db.refresh(m)
        return [self.to_schema(m) for m in models]

    def update(self, section: ReportSection) -> ReportSection:
        model = self.db.get(ReportSectionModel, section.section_id)
        if model is None:
            return self.create(section)
        for key, value in self._payload(section).items():
            setattr(model, key, value)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, section_id: str) -> ReportSection | None:
        model = self.db.get(ReportSectionModel, section_id)
        return self.to_schema(model) if model else None

    def list_by_report(self, report_id: str) -> list[ReportSection]:
        rows = self.db.scalars(
            select(ReportSectionModel)
            .where(ReportSectionModel.report_id == report_id)
            .order_by(ReportSectionModel.order_index.asc())
        ).all()
        return [self.to_schema(row) for row in rows]

    def delete_by_report(self, report_id: str) -> int:
        rows = self.db.scalars(
            select(ReportSectionModel).where(ReportSectionModel.report_id == report_id)
        ).all()
        for row in rows:
            self.db.delete(row)
        self.db.commit()
        return len(rows)

    @staticmethod
    def to_schema(model: ReportSectionModel) -> ReportSection:
        return ReportSection(
            section_id=model.section_id,
            report_id=model.report_id,
            section_type=model.section_type,
            title=model.title,
            order_index=model.order_index,
            content_markdown=model.content_markdown,
            content_json=dict(model.content_json or {}),
            linked_claim_ids=list(model.linked_claim_ids or []),
            linked_evidence_ids=list(model.linked_evidence_ids or []),
            linked_artifact_ids=list(model.linked_artifact_ids or []),
            linked_citation_ids=list(model.linked_citation_ids or []),
            status=model.status,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
