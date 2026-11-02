"""stage1 baseline tables

Revision ID: 20260423_0000
Revises:
Create Date: 2026-04-23

阶段 6 PR 6.1：补阶段 1 缺失的 baseline 迁移。

历史背景
--------
阶段 1（2026-04-15 前后）的 7 张基础表（assets / signals / diagnostic_sessions /
tool_calls / evidence_objects / blackboard_snapshots / audit_logs）从未写过
alembic 迁移 —— 当时直接靠 ``Base.metadata.create_all`` 建表，alembic 是
2026-04-24 才加上的（第一份 stage2 迁移），其 ``down_revision = None`` 表面上
看起来是迁移链的起点，但建的是 stage 2 表，**stage 1 基线表全部在迁移管控
之外**（``alembic模块分析与修改.md`` §2.2-2.4）。

本迁移补这一缺口，把阶段 1 的 7 张表纳入迁移链。

注意：阶段 1 的 ``evidence_objects`` schema 与当前 ``db/models.py`` 不完全
等价 —— 阶段 2 迁移 0001 给它加了 ``assumptions / quality_flags /
recommended_next_questions``，阶段 3 迁移 0002 又加了 ``refutes``。本迁移只
建阶段 1 时点的列。

链路改造：原 ``20260424_0001`` 的 ``down_revision`` 从 ``None`` 改为
``"20260423_0000"``（本迁移 ID），让迁移链从这里起步。
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260423_0000"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1) assets ---------------------------------------------------------
    op.create_table(
        "assets",
        sa.Column("asset_id", sa.String(length=64), primary_key=True),
        sa.Column("asset_name", sa.String(length=255), nullable=False),
        sa.Column("gearbox_type", sa.String(length=128), nullable=False),
        sa.Column("gear_config", sa.JSON(), nullable=False),
        sa.Column("sensors", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    # 2) signals --------------------------------------------------------
    op.create_table(
        "signals",
        sa.Column("signal_id", sa.String(length=64), primary_key=True),
        sa.Column("asset_id", sa.String(length=64), sa.ForeignKey("assets.asset_id"), nullable=False),
        sa.Column("file_uri", sa.Text(), nullable=False),
        sa.Column("sampling_rate_hz", sa.Float(), nullable=False),
        sa.Column("signal_unit", sa.String(length=64), nullable=False),
        sa.Column("channel_names", sa.JSON(), nullable=False),
        sa.Column("channel_count", sa.Integer(), nullable=False),
        sa.Column("duration_sec", sa.Float(), nullable=False),
        sa.Column("file_format", sa.String(length=16), nullable=False),
        sa.Column("tachometer_available", sa.Boolean(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("preview_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_signals_asset_id", "signals", ["asset_id"])

    # 3) diagnostic_sessions -------------------------------------------
    op.create_table(
        "diagnostic_sessions",
        sa.Column("session_id", sa.String(length=64), primary_key=True),
        sa.Column("asset_id", sa.String(length=64), sa.ForeignKey("assets.asset_id"), nullable=False),
        sa.Column("signal_ids", sa.JSON(), nullable=False),
        sa.Column("user_goal", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("blackboard_initialized", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_diagnostic_sessions_asset_id", "diagnostic_sessions", ["asset_id"])

    # 4) tool_calls -----------------------------------------------------
    op.create_table(
        "tool_calls",
        sa.Column("tool_call_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("skill_name", sa.String(length=128), nullable=False),
        sa.Column("diagnostic_question", sa.Text(), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("output", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_tool_calls_session_id", "tool_calls", ["session_id"])

    # 5) evidence_objects（阶段 1 时点列，阶段 2/3 加 4 列由后续迁移负责）
    op.create_table(
        "evidence_objects",
        sa.Column("evidence_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), nullable=False),
        sa.Column("evidence_type", sa.String(length=128), nullable=False),
        sa.Column("method", sa.String(length=128), nullable=False),
        sa.Column("confidence_hint", sa.Float(), nullable=False),
        sa.Column("observed", sa.JSON(), nullable=False),
        sa.Column("supports", sa.JSON(), nullable=False),
        sa.Column("does_not_prove", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_evidence_objects_session_id", "evidence_objects", ["session_id"])

    # 6) blackboard_snapshots ------------------------------------------
    op.create_table(
        "blackboard_snapshots",
        sa.Column("session_id", sa.String(length=64), sa.ForeignKey("diagnostic_sessions.session_id"), primary_key=True),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )

    # 7) audit_logs -----------------------------------------------------
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("event_type", sa.String(length=128), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_audit_logs_event_type", "audit_logs", ["event_type"])


def downgrade() -> None:
    # 删除顺序与 upgrade 相反，先删依赖方
    op.drop_index("ix_audit_logs_event_type", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_table("blackboard_snapshots")

    op.drop_index("ix_evidence_objects_session_id", table_name="evidence_objects")
    op.drop_table("evidence_objects")

    op.drop_index("ix_tool_calls_session_id", table_name="tool_calls")
    op.drop_table("tool_calls")

    op.drop_index("ix_diagnostic_sessions_asset_id", table_name="diagnostic_sessions")
    op.drop_table("diagnostic_sessions")

    op.drop_index("ix_signals_asset_id", table_name="signals")
    op.drop_table("signals")

    op.drop_table("assets")
