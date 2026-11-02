"""stage4 hypothesis and evidence graph tables

Revision ID: 20260424_0003
Revises: 20260424_0002
Create Date: 2026-04-24
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260424_0003"
down_revision = "20260424_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hypotheses",
        sa.Column("hypothesis_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("prior", sa.Float(), nullable=False),
        sa.Column("current_score", sa.Float(), nullable=False),
        sa.Column("confidence_level", sa.String(length=32), nullable=False),
        sa.Column("supporting_evidence_ids", sa.JSON(), nullable=False),
        sa.Column("contradicting_evidence_ids", sa.JSON(), nullable=False),
        sa.Column("missing_evidence", sa.JSON(), nullable=False),
        sa.Column("alternative_explanations", sa.JSON(), nullable=False),
        sa.Column("assumptions", sa.JSON(), nullable=False),
        sa.Column("next_best_questions", sa.JSON(), nullable=False),
        sa.Column("score_breakdown", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_hypotheses_session_id", "hypotheses", ["session_id"])
    op.create_index("ix_hypotheses_name", "hypotheses", ["name"])

    op.create_table(
        "evidence_graph_edges",
        sa.Column("edge_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("target_type", sa.String(length=32), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=False),
        sa.Column("relation", sa.String(length=32), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_evidence_graph_edges_session_id", "evidence_graph_edges", ["session_id"])
    op.create_index("ix_evidence_graph_edges_source_id", "evidence_graph_edges", ["source_id"])
    op.create_index("ix_evidence_graph_edges_target_id", "evidence_graph_edges", ["target_id"])
    op.create_index("ix_evidence_graph_edges_relation", "evidence_graph_edges", ["relation"])

    op.create_table(
        "contradictions",
        sa.Column("contradiction_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("hypothesis_id", sa.String(length=64), nullable=False),
        sa.Column("evidence_id", sa.String(length=64), nullable=False),
        sa.Column("rule_name", sa.String(length=128), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_contradictions_session_id", "contradictions", ["session_id"])
    op.create_index("ix_contradictions_hypothesis_id", "contradictions", ["hypothesis_id"])
    op.create_index("ix_contradictions_evidence_id", "contradictions", ["evidence_id"])


def downgrade() -> None:
    op.drop_index("ix_contradictions_evidence_id", table_name="contradictions")
    op.drop_index("ix_contradictions_hypothesis_id", table_name="contradictions")
    op.drop_index("ix_contradictions_session_id", table_name="contradictions")
    op.drop_table("contradictions")
    op.drop_index("ix_evidence_graph_edges_relation", table_name="evidence_graph_edges")
    op.drop_index("ix_evidence_graph_edges_target_id", table_name="evidence_graph_edges")
    op.drop_index("ix_evidence_graph_edges_source_id", table_name="evidence_graph_edges")
    op.drop_index("ix_evidence_graph_edges_session_id", table_name="evidence_graph_edges")
    op.drop_table("evidence_graph_edges")
    op.drop_index("ix_hypotheses_name", table_name="hypotheses")
    op.drop_index("ix_hypotheses_session_id", table_name="hypotheses")
    op.drop_table("hypotheses")
