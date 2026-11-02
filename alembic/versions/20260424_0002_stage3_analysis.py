"""stage3 analysis tables

Revision ID: 20260424_0002
Revises: 20260424_0001
Create Date: 2026-04-24
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260424_0002"
down_revision = "20260424_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("evidence_objects") as batch_op:
        batch_op.add_column(sa.Column("refutes", sa.JSON(), nullable=True))

    op.create_table(
        "analysis_results",
        sa.Column("analysis_result_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("signal_id", sa.String(length=64), sa.ForeignKey("signals.signal_id"), nullable=False),
        sa.Column("skill_name", sa.String(length=128), nullable=False),
        sa.Column("diagnostic_question", sa.Text(), nullable=False),
        sa.Column("signal_selection", sa.JSON(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("peak_table_id", sa.String(length=64), nullable=True),
        sa.Column("artifact_ids", sa.JSON(), nullable=False),
        sa.Column("cache_key", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_analysis_results_session_id", "analysis_results", ["session_id"])
    op.create_index("ix_analysis_results_signal_id", "analysis_results", ["signal_id"])
    op.create_index("ix_analysis_results_peak_table_id", "analysis_results", ["peak_table_id"])
    op.create_index("ix_analysis_results_cache_key", "analysis_results", ["cache_key"])

    op.create_table(
        "peak_tables",
        sa.Column("peak_table_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("signal_id", sa.String(length=64), sa.ForeignKey("signals.signal_id"), nullable=False),
        sa.Column("analysis_result_id", sa.String(length=64), nullable=True),
        sa.Column("x_unit", sa.String(length=32), nullable=False),
        sa.Column("peaks", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_peak_tables_session_id", "peak_tables", ["session_id"])
    op.create_index("ix_peak_tables_signal_id", "peak_tables", ["signal_id"])
    op.create_index("ix_peak_tables_analysis_result_id", "peak_tables", ["analysis_result_id"])

    op.create_table(
        "artifacts",
        sa.Column("artifact_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("analysis_result_id", sa.String(length=64), nullable=False),
        sa.Column("artifact_type", sa.String(length=64), nullable=False),
        sa.Column("uri", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_artifacts_session_id", "artifacts", ["session_id"])
    op.create_index("ix_artifacts_analysis_result_id", "artifacts", ["analysis_result_id"])


def downgrade() -> None:
    op.drop_index("ix_artifacts_analysis_result_id", table_name="artifacts")
    op.drop_index("ix_artifacts_session_id", table_name="artifacts")
    op.drop_table("artifacts")
    op.drop_index("ix_peak_tables_analysis_result_id", table_name="peak_tables")
    op.drop_index("ix_peak_tables_signal_id", table_name="peak_tables")
    op.drop_index("ix_peak_tables_session_id", table_name="peak_tables")
    op.drop_table("peak_tables")
    op.drop_index("ix_analysis_results_cache_key", table_name="analysis_results")
    op.drop_index("ix_analysis_results_peak_table_id", table_name="analysis_results")
    op.drop_index("ix_analysis_results_signal_id", table_name="analysis_results")
    op.drop_index("ix_analysis_results_session_id", table_name="analysis_results")
    op.drop_table("analysis_results")
    with op.batch_alter_table("evidence_objects") as batch_op:
        batch_op.drop_column("refutes")
