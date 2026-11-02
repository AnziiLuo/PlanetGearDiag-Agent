"""stage2 context and quality tables

Revision ID: 20260424_0001
Revises: 20260423_0000
Create Date: 2026-04-24
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260424_0001"
down_revision = "20260423_0000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("evidence_objects") as batch_op:
        batch_op.add_column(sa.Column("assumptions", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("quality_flags", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("recommended_next_questions", sa.JSON(), nullable=True))

    op.create_table(
        "theoretical_references",
        sa.Column("reference_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("signal_id", sa.String(length=64), sa.ForeignKey("signals.signal_id"), nullable=True),
        sa.Column("reliability", sa.String(length=32), nullable=False),
        sa.Column("member_speeds", sa.JSON(), nullable=False),
        sa.Column("mesh_frequency", sa.JSON(), nullable=False),
        sa.Column("sideband_candidates", sa.JSON(), nullable=False),
        sa.Column("order_references", sa.JSON(), nullable=False),
        sa.Column("assumptions", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_theoretical_references_session_id", "theoretical_references", ["session_id"])

    op.create_table(
        "quality_reports",
        sa.Column("quality_report_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("signal_id", sa.String(length=64), sa.ForeignKey("signals.signal_id"), nullable=False),
        sa.Column("overall_quality", sa.String(length=32), nullable=False),
        sa.Column("sampling", sa.JSON(), nullable=False),
        sa.Column("missing", sa.JSON(), nullable=False),
        sa.Column("saturation", sa.JSON(), nullable=False),
        sa.Column("stationarity", sa.JSON(), nullable=False),
        sa.Column("speed_variation", sa.JSON(), nullable=False),
        sa.Column("tachometer", sa.JSON(), nullable=False),
        sa.Column("recommended_analysis_domain", sa.JSON(), nullable=False),
        sa.Column("global_warnings", sa.JSON(), nullable=False),
        sa.Column("contraindications", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_quality_reports_session_id", "quality_reports", ["session_id"])
    op.create_index("ix_quality_reports_signal_id", "quality_reports", ["signal_id"])

    op.create_table(
        "signal_segments",
        sa.Column("segment_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("signal_id", sa.String(length=64), sa.ForeignKey("signals.signal_id"), nullable=False),
        sa.Column("start_sec", sa.Float(), nullable=False),
        sa.Column("end_sec", sa.Float(), nullable=False),
        sa.Column("quality_score", sa.Float(), nullable=False),
        sa.Column("recommended_for", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_signal_segments_session_id", "signal_segments", ["session_id"])
    op.create_index("ix_signal_segments_signal_id", "signal_segments", ["signal_id"])

    op.create_table(
        "tachometer_records",
        sa.Column("tachometer_id", sa.String(length=64), primary_key=True),
        sa.Column("signal_id", sa.String(length=64), sa.ForeignKey("signals.signal_id"), nullable=False),
        sa.Column("file_uri", sa.Text(), nullable=True),
        sa.Column("sampling_rate_hz", sa.Float(), nullable=True),
        sa.Column("rpm_series", sa.JSON(), nullable=False),
        sa.Column("time_series_sec", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_tachometer_records_signal_id", "tachometer_records", ["signal_id"])


def downgrade() -> None:
    op.drop_index("ix_tachometer_records_signal_id", table_name="tachometer_records")
    op.drop_table("tachometer_records")
    op.drop_index("ix_signal_segments_signal_id", table_name="signal_segments")
    op.drop_index("ix_signal_segments_session_id", table_name="signal_segments")
    op.drop_table("signal_segments")
    op.drop_index("ix_quality_reports_signal_id", table_name="quality_reports")
    op.drop_index("ix_quality_reports_session_id", table_name="quality_reports")
    op.drop_table("quality_reports")
    op.drop_index("ix_theoretical_references_session_id", table_name="theoretical_references")
    op.drop_table("theoretical_references")
    with op.batch_alter_table("evidence_objects") as batch_op:
        batch_op.drop_column("recommended_next_questions")
        batch_op.drop_column("quality_flags")
        batch_op.drop_column("assumptions")
