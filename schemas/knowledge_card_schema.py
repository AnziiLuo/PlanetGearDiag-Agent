from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


CardType = Literal[
    "paper_card",
    "method_card",
    "fault_feature_card",
    "formula_card",
    "case_card",
    "limitation_card",
    "manual_card",
]


ValidationLevel = Literal[
    "simulation",
    "lab_seeded_fault",
    "industrial_case",
    "review",
    "unknown",
]


class PaperCard(BaseModel):
    card_id: str
    card_type: Literal["paper_card"] = "paper_card"
    document_id: str

    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None

    asset_type: str | None = None
    fault_types: list[str] = Field(default_factory=list)
    methods: list[str] = Field(default_factory=list)
    signal_types: list[str] = Field(default_factory=list)
    operating_conditions: list[str] = Field(default_factory=list)

    main_findings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    required_inputs: list[str] = Field(default_factory=list)
    validated_on: ValidationLevel = "unknown"

    relevance_tags: list[str] = Field(default_factory=list)
    source_chunk_ids: list[str] = Field(default_factory=list)

    confidence: float | None = None
    created_at: datetime


class MethodCard(BaseModel):
    card_id: str
    card_type: Literal["method_card"] = "method_card"
    method_name: str
    document_id: str | None = None

    diagnostic_intents: list[str] = Field(default_factory=list)
    applicable_conditions: list[str] = Field(default_factory=list)
    contraindications: list[str] = Field(default_factory=list)

    required_inputs: list[str] = Field(default_factory=list)
    optional_inputs: list[str] = Field(default_factory=list)

    expected_evidence_types: list[str] = Field(default_factory=list)
    typical_outputs: list[str] = Field(default_factory=list)

    advantages: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    typical_failure_modes: list[str] = Field(default_factory=list)

    related_skills: list[str] = Field(default_factory=list)
    source_chunk_ids: list[str] = Field(default_factory=list)

    confidence: float | None = None
    created_at: datetime


class FaultFeatureCard(BaseModel):
    card_id: str
    card_type: Literal["fault_feature_card"] = "fault_feature_card"
    fault_type: str
    asset_type: str = "planetary_gearbox"

    expected_signal_features: list[str] = Field(default_factory=list)
    related_frequencies_or_orders: list[str] = Field(default_factory=list)
    useful_methods: list[str] = Field(default_factory=list)
    confusing_factors: list[str] = Field(default_factory=list)

    required_context: list[str] = Field(default_factory=list)
    missing_evidence_risks: list[str] = Field(default_factory=list)

    source_document_ids: list[str] = Field(default_factory=list)
    source_chunk_ids: list[str] = Field(default_factory=list)

    confidence: float | None = None
    created_at: datetime


class FormulaCard(BaseModel):
    card_id: str
    card_type: Literal["formula_card"] = "formula_card"
    formula_name: str
    asset_type: str = "planetary_gearbox"

    formula_text: str
    variables: dict[str, str] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list)
    applicable_configurations: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    related_skills: list[str] = Field(default_factory=list)
    source_document_ids: list[str] = Field(default_factory=list)
    source_chunk_ids: list[str] = Field(default_factory=list)

    created_at: datetime


class CaseCard(BaseModel):
    card_id: str
    card_type: Literal["case_card"] = "case_card"
    case_id: str | None = None

    asset_type: str
    gear_config: dict[str, object] = Field(default_factory=dict)
    operating_condition: str | None = None
    signal_types: list[str] = Field(default_factory=list)

    fault_label: str | None = None
    severity: str | None = None

    observed_features: list[str] = Field(default_factory=list)
    effective_methods: list[str] = Field(default_factory=list)
    misleading_methods: list[str] = Field(default_factory=list)
    expert_notes: list[str] = Field(default_factory=list)

    fault_label_source: str | None = None
    inspection_confirmed: bool | None = None
    expert_verified: bool | None = None
    confidence: float | None = None

    source_document_ids: list[str] = Field(default_factory=list)
    source_chunk_ids: list[str] = Field(default_factory=list)

    created_at: datetime


class LimitationCard(BaseModel):
    card_id: str
    card_type: Literal["limitation_card"] = "limitation_card"

    method_name: str | None = None
    evidence_type: str | None = None
    limitation_text: str

    affected_conditions: list[str] = Field(default_factory=list)
    risk_type: str | None = None

    recommended_mitigation: list[str] = Field(default_factory=list)
    related_skills: list[str] = Field(default_factory=list)

    source_document_ids: list[str] = Field(default_factory=list)
    source_chunk_ids: list[str] = Field(default_factory=list)

    created_at: datetime


class ManualCard(BaseModel):
    card_id: str
    card_type: Literal["manual_card"] = "manual_card"
    document_id: str
    asset_type: str
    manufacturer_or_source: str | None = None

    sensor_layout: list[str] = Field(default_factory=list)
    maintenance_instructions: list[str] = Field(default_factory=list)
    operating_limits: list[str] = Field(default_factory=list)

    source_chunk_ids: list[str] = Field(default_factory=list)
    created_at: datetime
