from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ParameterPlanModel
from schemas.analysis_schema import SignalSelection
from schemas.parameter_schema import ParameterPlan


class ParameterPlanRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, item: ParameterPlan) -> ParameterPlan:
        row = ParameterPlanModel(
            parameter_plan_id=item.parameter_plan_id,
            agent_run_id=item.agent_run_id,
            step_index=item.step_index,
            skill_name=item.skill_name,
            signal_selection=item.signal_selection.model_dump(),
            parameters=item.parameters,
            validation_passed=item.validation_passed,
            validation_issues=item.validation_issues,
            requires_human_confirmation=item.requires_human_confirmation,
            human_confirmation_reason=item.human_confirmation_reason,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return self.to_schema(row)

    def list_by_run(self, agent_run_id: str) -> list[ParameterPlan]:
        rows = self.db.scalars(
            select(ParameterPlanModel).where(ParameterPlanModel.agent_run_id == agent_run_id).order_by(ParameterPlanModel.step_index)
        ).all()
        return [self.to_schema(row) for row in rows]

    @staticmethod
    def to_schema(row: ParameterPlanModel) -> ParameterPlan:
        return ParameterPlan(
            parameter_plan_id=row.parameter_plan_id,
            agent_run_id=row.agent_run_id,
            step_index=row.step_index,
            skill_name=row.skill_name,
            signal_selection=SignalSelection.model_validate(row.signal_selection or {}),
            parameters=row.parameters or {},
            validation_passed=row.validation_passed,
            validation_issues=row.validation_issues or [],
            requires_human_confirmation=row.requires_human_confirmation,
            human_confirmation_reason=row.human_confirmation_reason,
            created_at=row.created_at.isoformat() if row.created_at else None,
        )
