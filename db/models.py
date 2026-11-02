from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from db.database import Base


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AssetModel(Base):
    __tablename__ = "assets"

    asset_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    asset_name: Mapped[str] = mapped_column(String(255), nullable=False)
    gearbox_type: Mapped[str] = mapped_column(String(128), nullable=False)
    gear_config: Mapped[dict] = mapped_column(JSON, default=dict)
    sensors: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class SignalModel(Base):
    __tablename__ = "signals"

    signal_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.asset_id"), nullable=False, index=True)
    file_uri: Mapped[str] = mapped_column(Text, nullable=False)
    sampling_rate_hz: Mapped[float] = mapped_column(Float, nullable=False)
    signal_unit: Mapped[str] = mapped_column(String(64), nullable=False)
    channel_names: Mapped[list] = mapped_column(JSON, default=list)
    channel_count: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)
    tachometer_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    preview_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class DiagnosticSessionModel(Base):
    __tablename__ = "diagnostic_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.asset_id"), nullable=False, index=True)
    signal_ids: Mapped[list] = mapped_column(JSON, default=list)
    user_goal: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="created", nullable=False)
    blackboard_initialized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class ToolCallModel(Base):
    __tablename__ = "tool_calls"

    tool_call_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    skill_name: Mapped[str] = mapped_column(String(128), nullable=False)
    diagnostic_question: Mapped[str] = mapped_column(Text, nullable=False)
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class EvidenceModel(Base):
    __tablename__ = "evidence_objects"

    evidence_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    evidence_type: Mapped[str] = mapped_column(String(128), nullable=False)
    method: Mapped[str] = mapped_column(String(128), nullable=False)
    confidence_hint: Mapped[float] = mapped_column(Float, nullable=False)
    observed: Mapped[dict] = mapped_column(JSON, default=dict)
    supports: Mapped[list] = mapped_column(JSON, default=list)
    refutes: Mapped[list] = mapped_column(JSON, default=list)
    does_not_prove: Mapped[list] = mapped_column(JSON, default=list)
    limitations: Mapped[list] = mapped_column(JSON, default=list)
    assumptions: Mapped[list] = mapped_column(JSON, default=list)
    quality_flags: Mapped[list] = mapped_column(JSON, default=list)
    recommended_next_questions: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class BlackboardModel(Base):
    __tablename__ = "blackboard_snapshots"

    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("diagnostic_sessions.session_id"), primary_key=True)
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive)


class TheoreticalReferenceModel(Base):
    __tablename__ = "theoretical_references"

    reference_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    signal_id: Mapped[str | None] = mapped_column(ForeignKey("signals.signal_id"), nullable=True, index=True)
    reliability: Mapped[str] = mapped_column(String(32), nullable=False)
    member_speeds: Mapped[list] = mapped_column(JSON, default=list)
    mesh_frequency: Mapped[dict] = mapped_column(JSON, default=dict)
    sideband_candidates: Mapped[list] = mapped_column(JSON, default=list)
    order_references: Mapped[list] = mapped_column(JSON, default=list)
    speed_reference: Mapped[dict] = mapped_column(JSON, default=dict)
    assumptions: Mapped[list] = mapped_column(JSON, default=list)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class QualityReportModel(Base):
    __tablename__ = "quality_reports"

    quality_report_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("signals.signal_id"), nullable=False, index=True)
    overall_quality: Mapped[str] = mapped_column(String(32), nullable=False)
    sampling: Mapped[dict] = mapped_column(JSON, default=dict)
    missing: Mapped[dict] = mapped_column(JSON, default=dict)
    saturation: Mapped[dict] = mapped_column(JSON, default=dict)
    stationarity: Mapped[dict] = mapped_column(JSON, default=dict)
    speed_variation: Mapped[dict] = mapped_column(JSON, default=dict)
    tachometer: Mapped[dict] = mapped_column(JSON, default=dict)
    recommended_analysis_domain: Mapped[list] = mapped_column(JSON, default=list)
    global_warnings: Mapped[list] = mapped_column(JSON, default=list)
    contraindications: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class SignalSegmentModel(Base):
    __tablename__ = "signal_segments"

    segment_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("signals.signal_id"), nullable=False, index=True)
    start_sec: Mapped[float] = mapped_column(Float, nullable=False)
    end_sec: Mapped[float] = mapped_column(Float, nullable=False)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False)
    recommended_for: Mapped[list] = mapped_column(JSON, default=list)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class TachometerRecordModel(Base):
    __tablename__ = "tachometer_records"

    tachometer_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("signals.signal_id"), nullable=False, index=True)
    file_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    sampling_rate_hz: Mapped[float | None] = mapped_column(Float, nullable=True)
    rpm_series: Mapped[list] = mapped_column(JSON, default=list)
    time_series_sec: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class AnalysisResultModel(Base):
    __tablename__ = "analysis_results"

    analysis_result_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("signals.signal_id"), nullable=False, index=True)
    skill_name: Mapped[str] = mapped_column(String(128), nullable=False)
    diagnostic_question: Mapped[str] = mapped_column(Text, nullable=False)
    signal_selection: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    peak_table_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    artifact_ids: Mapped[list] = mapped_column(JSON, default=list)
    cache_key: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class PeakTableModel(Base):
    __tablename__ = "peak_tables"

    peak_table_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("signals.signal_id"), nullable=False, index=True)
    analysis_result_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    x_unit: Mapped[str] = mapped_column(String(32), nullable=False)
    peaks: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class ArtifactModel(Base):
    __tablename__ = "artifacts"

    artifact_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    analysis_result_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    artifact_type: Mapped[str] = mapped_column(String(64), nullable=False)
    uri: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class AuditLogModel(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(128), index=True)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class HypothesisModel(Base):
    __tablename__ = "hypotheses"

    hypothesis_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    prior: Mapped[float] = mapped_column(Float, nullable=False)
    current_score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(32), nullable=False)
    supporting_evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    contradicting_evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    missing_evidence: Mapped[list] = mapped_column(JSON, default=list)
    alternative_explanations: Mapped[list] = mapped_column(JSON, default=list)
    assumptions: Mapped[list] = mapped_column(JSON, default=list)
    next_best_questions: Mapped[list] = mapped_column(JSON, default=list)
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)


class EvidenceGraphEdgeModel(Base):
    __tablename__ = "evidence_graph_edges"

    edge_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    relation: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class ContradictionModel(Base):
    __tablename__ = "contradictions"

    contradiction_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    hypothesis_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    evidence_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rule_name: Mapped[str] = mapped_column(String(128), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class AgentRunModel(Base):
    __tablename__ = "agent_runs"

    agent_run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="created")
    run_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="single_step")
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="mock")
    allow_human_gate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    current_step_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    report_language: Mapped[str] = mapped_column(String(2), nullable=False, default="zh", server_default="zh")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)


class AgentMessageModel(Base):
    __tablename__ = "agent_messages"

    agent_message_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    agent_run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.agent_run_id"), nullable=False, index=True)
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    message_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class ParameterPlanModel(Base):
    __tablename__ = "parameter_plans"

    parameter_plan_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    agent_run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.agent_run_id"), nullable=False, index=True)
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    skill_name: Mapped[str] = mapped_column(String(128), nullable=False)
    signal_selection: Mapped[dict] = mapped_column(JSON, default=dict)
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    validation_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    validation_issues: Mapped[list] = mapped_column(JSON, default=list)
    requires_human_confirmation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    human_confirmation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class ValidationRecordModel(Base):
    __tablename__ = "validation_records"

    validation_record_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    agent_run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.agent_run_id"), nullable=False, index=True)
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    rule_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class DocumentModel(Base):
    __tablename__ = "documents"

    document_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_uri: Mapped[str] = mapped_column(Text, nullable=False)
    file_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)

    document_type: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    parse_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    chunk_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    embedding_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, onupdate=utcnow_naive)


class DocumentChunkModel(Base):
    __tablename__ = "document_chunks"

    chunk_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.document_id"), nullable=False, index=True)

    chunk_type: Mapped[str] = mapped_column(String(32), nullable=False, default="generic")
    section_title: Mapped[str | None] = mapped_column(String(512), nullable=True)

    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    page_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_end: Mapped[int | None] = mapped_column(Integer, nullable=True)

    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    embedding_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    bm25_indexed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class KnowledgeCardModel(Base):
    __tablename__ = "knowledge_cards"

    card_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    card_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.document_id"), nullable=True, index=True)
    title_or_name: Mapped[str] = mapped_column(String(512), nullable=False)

    card_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class EmbeddingModel(Base):
    __tablename__ = "embeddings"

    embedding_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    item_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    item_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    dim: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    embedding_json: Mapped[list] = mapped_column(JSON, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class RetrievalQueryModel(Base):
    __tablename__ = "retrieval_queries"

    query_id: Mapped[str] = mapped_column(String(64), primary_key=True)

    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    agent_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    agent_step_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    expanded_queries_json: Mapped[list] = mapped_column(JSON, default=list)
    metadata_filters_json: Mapped[dict] = mapped_column(JSON, default=dict)
    top_k: Mapped[int] = mapped_column(Integer, nullable=False, default=8)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class RetrievalResultModel(Base):
    __tablename__ = "retrieval_results"

    result_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    query_id: Mapped[str] = mapped_column(ForeignKey("retrieval_queries.query_id"), nullable=False, index=True)

    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    retrieval_mode: Mapped[str] = mapped_column(String(32), nullable=False)

    items_json: Mapped[list] = mapped_column(JSON, default=list)
    warnings_json: Mapped[list] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class RAGClaimModel(Base):
    __tablename__ = "rag_claims"

    rag_claim_id: Mapped[str] = mapped_column(String(64), primary_key=True)

    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    agent_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    agent_step_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    claim_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)

    claim_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class CitationModel(Base):
    __tablename__ = "citations"

    citation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    rag_claim_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    source_document_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_chunk_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_card_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    citation_json: Mapped[dict] = mapped_column(JSON, default=dict)
    citation_context: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class ClaimVerificationModel(Base):
    __tablename__ = "claim_verifications"

    verification_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    rag_claim_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)

    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    supporting_source_ids: Mapped[list] = mapped_column(JSON, default=list)
    contradicting_source_ids: Mapped[list] = mapped_column(JSON, default=list)
    warnings: Mapped[list] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class ReportModel(Base):
    __tablename__ = "reports"

    report_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_sessions.session_id"), nullable=False, index=True)
    agent_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    report_type: Mapped[str] = mapped_column(String(64), nullable=False)
    template_name: Mapped[str] = mapped_column(String(128), nullable=False)

    title: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", index=True)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="zh")

    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    parent_report_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    section_ids: Mapped[list] = mapped_column(JSON, default=list)
    claim_ids: Mapped[list] = mapped_column(JSON, default=list)
    export_ids: Mapped[list] = mapped_column(JSON, default=list)
    validation_result_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    report_json: Mapped[dict] = mapped_column(JSON, default=dict)
    user_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, onupdate=utcnow_naive)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ReportSectionModel(Base):
    __tablename__ = "report_sections"

    section_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.report_id"), nullable=False, index=True)

    section_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)

    content_markdown: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content_json: Mapped[dict] = mapped_column(JSON, default=dict)

    linked_claim_ids: Mapped[list] = mapped_column(JSON, default=list)
    linked_evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    linked_artifact_ids: Mapped[list] = mapped_column(JSON, default=list)
    linked_citation_ids: Mapped[list] = mapped_column(JSON, default=list)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, onupdate=utcnow_naive)


class ReportClaimModel(Base):
    __tablename__ = "report_claims"

    claim_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.report_id"), nullable=False, index=True)
    section_id: Mapped[str | None] = mapped_column(ForeignKey("report_sections.section_id"), nullable=True, index=True)

    claim_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_strength: Mapped[str] = mapped_column(String(32), nullable=False, default="observation")

    claim_json: Mapped[dict] = mapped_column(JSON, default=dict)
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unchecked", index=True)

    confidence_level: Mapped[str | None] = mapped_column(String(32), nullable=True)
    support_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    is_user_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, onupdate=utcnow_naive)


class ReportValidationModel(Base):
    __tablename__ = "report_validations"

    validation_result_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.report_id"), nullable=False, index=True)

    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    issue_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    high_issue_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    medium_issue_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    low_issue_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    faithfulness_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    citation_coverage_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    evidence_coverage_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_language_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    validation_json: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class ReportExportModel(Base):
    __tablename__ = "report_exports"

    export_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.report_id"), nullable=False, index=True)

    format: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    file_uri: Mapped[str] = mapped_column(Text, nullable=False)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    warnings: Mapped[list] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class ReportAuditLogModel(Base):
    __tablename__ = "report_audit_logs"

    audit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    report_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    review_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


# ----------------------------------------------------------------------
# 阶段六 b: NotebookLM 后端的三张表
# ----------------------------------------------------------------------

class NotebookLMNotebookModel(Base):
    """阶段六 b:我们使用过的 NotebookLM 笔记本。

    立场:NotebookLM 自家把 notebook 看作"sources 容器",我们这边只保留映射。
    ``mode`` 区分 shared 与 per_session;``ttl_expires_at`` 用于 per_session 模式下
    定时清理(防止配额被无限占用)。
    """

    __tablename__ = "notebooklm_notebooks"

    notebook_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), default="shared", nullable=False)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    source_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, onupdate=utcnow_naive)
    ttl_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class NotebookLMSourceModel(Base):
    """阶段六 b:NotebookLM 中 source 与本地 documents.document_id 的双向映射。

    当用户在 UI 上传 PDF/URL/Text 时:
    - 先在 ``documents`` 表落地基本元数据(asset_types/methods 等);
    - 调 NotebookLM client 上传得到 source_id;
    - 在本表挂一条记录,实现 doc↔source 互查。
    """

    __tablename__ = "notebooklm_sources"

    source_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    notebook_id: Mapped[str] = mapped_column(
        ForeignKey("notebooklm_notebooks.notebook_id"), nullable=False, index=True
    )
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.document_id"), nullable=False, index=True
    )

    source_kind: Mapped[str] = mapped_column(String(16), nullable=False, default="file")
    original_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    upload_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, onupdate=utcnow_naive)


class NotebookLMChatModel(Base):
    """阶段六 b:每次 NotebookLM chat 的审计记录。

    用于:
    - UI 调试 / 评测重放(把 query/answer/inline_citations 都存起来);
    - AnswerCache 实现 (cache_hit=True 的命中也写一条便于审计);
    - 后续可基于此做命中率 / latency 指标。
    """

    __tablename__ = "notebooklm_chats"

    chat_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    thread_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    notebook_id: Mapped[str] = mapped_column(
        ForeignKey("notebooklm_notebooks.notebook_id"), nullable=False, index=True
    )

    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    agent_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent_step_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    queried_source_ids: Mapped[list] = mapped_column(JSON, default=list)

    answer_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    inline_citations: Mapped[list] = mapped_column(JSON, default=list)
    pseudo_chunk_ids: Mapped[list] = mapped_column(JSON, default=list)

    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
