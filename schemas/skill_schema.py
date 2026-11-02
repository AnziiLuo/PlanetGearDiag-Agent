from __future__ import annotations

from pydantic import BaseModel, Field


class SkillActionCard(BaseModel):
    name: str
    description: str
    diagnostic_intents: list[str] = Field(default_factory=list)
    evidence_targets: list[str] = Field(default_factory=list)
    required_inputs: list[str] = Field(default_factory=list)
    preconditions: list[str] = Field(default_factory=list)
    contraindications: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    does_not_prove: list[str] = Field(default_factory=list)
    typical_failure_modes: list[str] = Field(default_factory=list)
    recommended_followups: list[str] = Field(default_factory=list)


class SkillRunRequest(BaseModel):
    session_id: str
    diagnostic_question: str = Field(min_length=1)
    parameters: dict[str, object] = Field(default_factory=dict)


class SkillRunResponse(BaseModel):
    tool_call_id: str
    status: str
    output: dict[str, object]
    evidence_ids: list[str]
