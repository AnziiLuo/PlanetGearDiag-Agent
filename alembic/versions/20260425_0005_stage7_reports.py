"""stage7 report and human review tables

Revision ID: 20260425_0005
Revises: 20260424_0004
Create Date: 2026-04-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260425_0005"
down_revision = "20260424_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reports",
        sa.Column("report_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("agent_run_id", sa.String(length=64), nullable=True),
        sa.Column("report_type", sa.String(length=64), nullable=False),
        sa.Column("template_name", sa.String(length=128), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("parent_report_id", sa.String(length=64), nullable=True),
        sa.Column("section_ids", sa.JSON(), nullable=False),
        sa.Column("claim_ids", sa.JSON(), nullable=False),
        sa.Column("export_ids", sa.JSON(), nullable=False),
        sa.Column("validation_result_id", sa.String(length=64), nullable=True),
        sa.Column("review_id", sa.String(length=64), nullable=True),
        sa.Column("report_json", sa.JSON(), nullable=False),
        sa.Column("user_instructions", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("finalized_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_reports_session_id", "reports", ["session_id"])
    op.create_index("ix_reports_status", "reports", ["status"])

    op.create_table(
        "report_sections",
        sa.Column("section_id", sa.String(length=64), primary_key=True),
        sa.Column("report_id", sa.String(length=64), sa.ForeignKey("reports.report_id"), nullable=False),
        sa.Column("section_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column("content_markdown", sa.Text(), nullable=False),
        sa.Column("content_json", sa.JSON(), nullable=False),
        sa.Column("linked_claim_ids", sa.JSON(), nullable=False),
        sa.Column("linked_evidence_ids", sa.JSON(), nullable=False),
        sa.Column("linked_artifact_ids", sa.JSON(), nullable=False),
        sa.Column("linked_citation_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_report_sections_report_id", "report_sections", ["report_id"])

    op.create_table(
        "report_claims",
        sa.Column("claim_id", sa.String(length=64), primary_key=True),
        sa.Column("report_id", sa.String(length=64), sa.ForeignKey("reports.report_id"), nullable=False),
        sa.Column("section_id", sa.String(length=64), sa.ForeignKey("report_sections.section_id"), nullable=True),
        sa.Column("claim_type", sa.String(length=64), nullable=False),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("claim_strength", sa.String(length=32), nullable=False),
        sa.Column("claim_json", sa.JSON(), nullable=False),
        sa.Column("validation_status", sa.String(length=32), nullable=False),
        sa.Column("confidence_level", sa.String(length=32), nullable=True),
        sa.Column("support_score", sa.Float(), nullable=True),
        sa.Column("is_user_edited", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_report_claims_report_id", "report_claims", ["report_id"])
    op.create_index("ix_report_claims_section_id", "report_claims", ["section_id"])

    op.create_table(
        "report_validations",
        sa.Column("validation_result_id", sa.String(length=64), primary_key=True),
        sa.Column("report_id", sa.String(length=64), sa.ForeignKey("reports.report_id"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("issue_count", sa.Integer(), nullable=False),
        sa.Column("high_issue_count", sa.Integer(), nullable=False),
        sa.Column("medium_issue_count", sa.Integer(), nullable=False),
        sa.Column("low_issue_count", sa.Integer(), nullable=False),
        sa.Column("faithfulness_score", sa.Float(), nullable=True),
        sa.Column("citation_coverage_score", sa.Float(), nullable=True),
        sa.Column("evidence_coverage_score", sa.Float(), nullable=True),
        sa.Column("confidence_language_score", sa.Float(), nullable=True),
        sa.Column("validation_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_report_validations_report_id", "report_validations", ["report_id"])

    op.create_table(
        "report_exports",
        sa.Column("export_id", sa.String(length=64), primary_key=True),
        sa.Column("report_id", sa.String(length=64), sa.ForeignKey("reports.report_id"), nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("file_uri", sa.Text(), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_report_exports_report_id", "report_exports", ["report_id"])

    op.create_table(
        "human_reviews",
        sa.Column("review_id", sa.String(length=64), primary_key=True),
        sa.Column("report_id", sa.String(length=64), sa.ForeignKey("reports.report_id"), nullable=False),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("requested_by", sa.String(length=128), nullable=True),
        sa.Column("reviewer_role", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("required_checks", sa.JSON(), nullable=False),
        sa.Column("review_json", sa.JSON(), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=True),
        sa.Column("reviewer", sa.String(length=128), nullable=True),
        sa.Column("decision_comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_human_reviews_report_id", "human_reviews", ["report_id"])
    op.create_index("ix_human_reviews_session_id", "human_reviews", ["session_id"])

    op.create_table(
        "review_comments",
        sa.Column("comment_id", sa.String(length=64), primary_key=True),
        sa.Column("review_id", sa.String(length=64), sa.ForeignKey("human_reviews.review_id"), nullable=False),
        sa.Column("report_id", sa.String(length=64), sa.ForeignKey("reports.report_id"), nullable=False),
        sa.Column("section_id", sa.String(length=64), nullable=True),
        sa.Column("claim_id", sa.String(length=64), nullable=True),
        sa.Column("author", sa.String(length=128), nullable=False),
        sa.Column("comment_text", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_review_comments_review_id", "review_comments", ["review_id"])

    op.create_table(
        "report_audit_logs",
        sa.Column("audit_id", sa.String(length=64), primary_key=True),
        sa.Column("report_id", sa.String(length=64), nullable=True),
        sa.Column("review_id", sa.String(length=64), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_report_audit_logs_report_id", "report_audit_logs", ["report_id"])
    op.create_index("ix_report_audit_logs_event_type", "report_audit_logs", ["event_type"])


def downgrade() -> None:
    op.drop_index("ix_report_audit_logs_event_type", table_name="report_audit_logs")
    op.drop_index("ix_report_audit_logs_report_id", table_name="report_audit_logs")
    op.drop_table("report_audit_logs")

    op.drop_index("ix_review_comments_review_id", table_name="review_comments")
    op.drop_table("review_comments")

    op.drop_index("ix_human_reviews_session_id", table_name="human_reviews")
    op.drop_index("ix_human_reviews_report_id", table_name="human_reviews")
    op.drop_table("human_reviews")

    op.drop_index("ix_report_exports_report_id", table_name="report_exports")
    op.drop_table("report_exports")

    op.drop_index("ix_report_validations_report_id", table_name="report_validations")
    op.drop_table("report_validations")

    op.drop_index("ix_report_claims_section_id", table_name="report_claims")
    op.drop_index("ix_report_claims_report_id", table_name="report_claims")
    op.drop_table("report_claims")

    op.drop_index("ix_report_sections_report_id", table_name="report_sections")
    op.drop_table("report_sections")

    op.drop_index("ix_reports_status", table_name="reports")
    op.drop_index("ix_reports_session_id", table_name="reports")
    op.drop_table("reports")
