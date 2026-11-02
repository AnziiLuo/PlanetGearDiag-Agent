from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import DiagnosticSessionModel
from schemas.session_schema import DiagnosticSessionResponse


class SessionRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        session_id: str,
        asset_id: str,
        signal_ids: list[str],
        user_goal: str,
        blackboard_initialized: bool,
    ) -> DiagnosticSessionResponse:
        model = DiagnosticSessionModel(
            session_id=session_id,
            asset_id=asset_id,
            signal_ids=signal_ids,
            user_goal=user_goal,
            status="created",
            blackboard_initialized=blackboard_initialized,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, session_id: str) -> DiagnosticSessionResponse | None:
        model = self.db.get(DiagnosticSessionModel, session_id)
        return self.to_schema(model) if model else None

    def list_recent(
        self, limit: int = 50, asset_id: str | None = None
    ) -> list[DiagnosticSessionResponse]:
        """新前端"诊断会话历史"下拉用. 按 created_at desc. 可按 asset_id 过滤."""
        stmt = select(DiagnosticSessionModel)
        if asset_id is not None:
            stmt = stmt.where(DiagnosticSessionModel.asset_id == asset_id)
        stmt = stmt.order_by(DiagnosticSessionModel.created_at.desc()).limit(limit)
        rows = self.db.scalars(stmt).all()
        return [self.to_schema(row) for row in rows]

    def list_distinct_goals(self, limit: int = 20) -> list[str]:
        """新前端"诊断目标·历史记录"下拉用. 取近 limit 条不同 user_goal."""
        # SQLite 不支持 DISTINCT ON, 用 GROUP BY + MAX(created_at) 模拟"每条 goal 最近一次"
        # 然后整体按 MAX(created_at) desc 排序, 取前 limit.
        from sqlalchemy import func

        stmt = (
            select(
                DiagnosticSessionModel.user_goal,
                func.max(DiagnosticSessionModel.created_at).label("last_used"),
            )
            .group_by(DiagnosticSessionModel.user_goal)
            .order_by(func.max(DiagnosticSessionModel.created_at).desc())
            .limit(limit)
        )
        rows = self.db.execute(stmt).all()
        return [r[0] for r in rows if r[0]]

    @staticmethod
    def to_schema(model: DiagnosticSessionModel) -> DiagnosticSessionResponse:
        return DiagnosticSessionResponse(
            session_id=model.session_id,
            asset_id=model.asset_id,
            signal_ids=model.signal_ids or [],
            user_goal=model.user_goal,
            status=model.status,
            blackboard_initialized=model.blackboard_initialized,
            created_at=model.created_at,
        )
