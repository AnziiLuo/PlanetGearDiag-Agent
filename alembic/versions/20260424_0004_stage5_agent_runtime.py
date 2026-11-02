"""stage5 agent runtime tables

Revision ID: 20260424_0004
Revises: 20260424_0003
Create Date: 2026-04-24
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260424_0004"
down_revision = "20260424_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_runs",
        sa.Column("agent_run_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("run_mode", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("allow_human_gate", sa.Boolean(), nullable=False),
        sa.Column("max_steps", sa.Integer(), nullable=False),
        sa.Column("current_step_index", sa.Integer(), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_agent_runs_session_id", "agent_runs", ["session_id"])

    op.create_table(
        "agent_steps",
        sa.Column("agent_step_id", sa.String(length=64), primary_key=True),
        sa.Column("agent_run_id", sa.String(length=64), sa.ForeignKey("agent_runs.agent_run_id"), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("planner_question", sa.Text(), nullable=False),
        sa.Column("tool_decision_id", sa.String(length=64), nullable=True),
        sa.Column("parameter_plan_id", sa.String(length=64), nullable=True),
        sa.Column("tool_call_id", sa.String(length=64), nullable=True),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("stop_decision", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_agent_steps_agent_run_id", "agent_steps", ["agent_run_id"])

    op.create_table(
        "agent_messages",
        sa.Column("agent_message_id", sa.String(length=64), primary_key=True),
        sa.Column("agent_run_id", sa.String(length=64), sa.ForeignKey("agent_runs.agent_run_id"), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("message_type", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_agent_messages_agent_run_id", "agent_messages", ["agent_run_id"])

    op.create_table(
        "tool_decisions",
        sa.Column("tool_decision_id", sa.String(length=64), primary_key=True),
        sa.Column("agent_run_id", sa.String(length=64), sa.ForeignKey("agent_runs.agent_run_id"), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("decision_type", sa.String(length=32), nullable=False),
        sa.Column("diagnostic_question", sa.Text(), nullable=False),
        sa.Column("selected_skill_name", sa.String(length=128), nullable=True),
        sa.Column("candidate_skills", sa.JSON(), nullable=False),
        sa.Column("selection_rationale", sa.Text(), nullable=False),
        sa.Column("rejected_reasons", sa.JSON(), nullable=False),
        sa.Column("expected_information_gain", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_tool_decisions_agent_run_id", "tool_decisions", ["agent_run_id"])

    op.create_table(
        "parameter_plans",
        sa.Column("parameter_plan_id", sa.String(length=64), primary_key=True),
        sa.Column("agent_run_id", sa.String(length=64), sa.ForeignKey("agent_runs.agent_run_id"), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("skill_name", sa.String(length=128), nullable=False),
        sa.Column("signal_selection", sa.JSON(), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("validation_passed", sa.Boolean(), nullable=False),
        sa.Column("validation_issues", sa.JSON(), nullable=False),
        sa.Column("requires_human_confirmation", sa.Boolean(), nullable=False),
        sa.Column("human_confirmation_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_parameter_plans_agent_run_id", "parameter_plans", ["agent_run_id"])

    op.create_table(
        "validation_records",
        sa.Column("validation_record_id", sa.String(length=64), primary_key=True),
        sa.Column("agent_run_id", sa.String(length=64), sa.ForeignKey("agent_runs.agent_run_id"), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("rule_name", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_validation_records_agent_run_id", "validation_records", ["agent_run_id"])

    op.create_table(
        "human_gates",
        sa.Column("human_gate_id", sa.String(length=64), primary_key=True),
        sa.Column("agent_run_id", sa.String(length=64), sa.ForeignKey("agent_runs.agent_run_id"), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("action_payload", sa.JSON(), nullable=False),
        sa.Column("reviewed_by", sa.String(length=128), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_human_gates_agent_run_id", "human_gates", ["agent_run_id"])


def downgrade() -> None:
    op.drop_index("ix_human_gates_agent_run_id", table_name="human_gates")
    op.drop_table("human_gates")
    op.drop_index("ix_validation_records_agent_run_id", table_name="validation_records")
    op.drop_table("validation_records")
    op.drop_index("ix_parameter_plans_agent_run_id", table_name="parameter_plans")
    op.drop_table("parameter_plans")
    op.drop_index("ix_tool_decisions_agent_run_id", table_name="tool_decisions")
    op.drop_table("tool_decisions")
    op.drop_index("ix_agent_messages_agent_run_id", table_name="agent_messages")
    op.drop_table("agent_messages")
    op.drop_index("ix_agent_steps_agent_run_id", table_name="agent_steps")
    op.drop_table("agent_steps")
    op.drop_index("ix_agent_runs_session_id", table_name="agent_runs")
    op.drop_table("agent_runs")
