from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from schemas.analysis_schema import SignalSelection


ParameterSourceKind = Literal[
    "user",
    "default",
    "agent",
    "theoretical_reference",
    "quality_state",
    "usable_segment",
    "previous_tool_result",
    "skill_action_card",
]


class ParameterSource(BaseModel):
    name: str
    value: Any
    source: ParameterSourceKind
    reason: str | None = None


class ParameterValidationIssue(BaseModel):
    field: str
    severity: Literal["low", "medium", "high"] = "medium"
    message: str
    fix_applied: bool = False
    fixed_value: Any | None = None


class ParameterPlan(BaseModel):
    parameter_plan_id: str
    agent_run_id: str
    step_index: int
    skill_name: str
    signal_selection: SignalSelection
    parameters: dict[str, object] = Field(default_factory=dict)
    validation_passed: bool = True
    validation_issues: list[str] = Field(default_factory=list)
    requires_human_confirmation: bool = False
    human_confirmation_reason: str | None = None
    created_at: str | None = None
    parameter_sources: list[ParameterSource] = Field(default_factory=list)
    structured_validation_issues: list[ParameterValidationIssue] = Field(default_factory=list)
    diagnostic_question: str | None = None


class ValidationRecord(BaseModel):
    validation_record_id: str
    agent_run_id: str
    step_index: int
    rule_name: str
    status: str
    message: str
    created_at: str | None = None
