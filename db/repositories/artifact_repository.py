from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ArtifactModel
from schemas.artifact_schema import ArtifactRecord


class ArtifactRepository:
    def __init__(self, db: Session):
        self.db = db

    def create_many(self, items: list[ArtifactRecord]) -> list[ArtifactRecord]:
        models = [
            ArtifactModel(
                artifact_id=item.artifact_id,
                session_id=item.session_id,
                analysis_result_id=item.analysis_result_id,
                artifact_type=item.artifact_type,
                uri=item.uri,
                metadata_json=item.metadata,
            )
            for item in items
        ]
        self.db.add_all(models)
        self.db.commit()
        for model in models:
            self.db.refresh(model)
        return [self.to_schema(model) for model in models]

    def get(self, artifact_id: str) -> ArtifactRecord | None:
        row = self.db.get(ArtifactModel, artifact_id)
        return self.to_schema(row) if row else None

    def list_by_session(self, session_id: str) -> list[ArtifactRecord]:
        rows = self.db.scalars(select(ArtifactModel).where(ArtifactModel.session_id == session_id)).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(row: ArtifactModel) -> ArtifactRecord:
        return ArtifactRecord(
            artifact_id=row.artifact_id,
            session_id=row.session_id,
            analysis_result_id=row.analysis_result_id,
            artifact_type=row.artifact_type,
            uri=row.uri,
            metadata=row.metadata_json or {},
        )
