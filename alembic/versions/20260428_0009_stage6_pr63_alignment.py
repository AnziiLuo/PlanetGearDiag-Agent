"""stage6 PR 6.3 alignment - missing indices and NOT NULL drift fixes

Revision ID: 20260428_0009
Revises: 20260427_0008
Create Date: 2026-05-06

阶段 6 PR 6.3：让 ``alembic check`` 通过。

历史背景
--------
``重构实施方案.md`` §7.3 验收标准要求 ``alembic check`` 显示 models 与 head 一致。
PR 6.1/6.2 把覆盖率从 25/55 表补到 55/55，但与 ``db/models.py`` 之间仍有两类
列级 drift（参见 ``tests/contract/test_alembic_sync.py`` 旧版本 docstring 与
``alembic check`` 输出）：

1. **11 个 ``ix_*`` 索引漏写** —— 模型里写了 ``index=True``，stage 1-7 的
   ``op.create_table(...)`` 没跟着 ``op.create_index``：

   - ``ix_theoretical_references_signal_id``  (stage 2)
   - ``ix_reports_agent_run_id`` / ``ix_reports_parent_report_id``  (stage 7)
   - ``ix_report_sections_section_type``  (stage 7)
   - ``ix_report_claims_claim_type`` / ``ix_report_claims_validation_status``  (stage 7)
   - ``ix_report_validations_status``  (stage 7)
   - ``ix_report_exports_format``  (stage 7)
   - ``ix_human_reviews_status``  (stage 7)
   - ``ix_review_comments_report_id``  (stage 7)
   - ``ix_report_audit_logs_review_id``  (stage 7)

2. **5 列 NOT NULL drift** —— 模型用 SQLAlchemy 2.0 ``Mapped[T]`` (非 Optional)
   推断为 ``nullable=False``，迁移建表时按 SQLAlchemy 默认写成 ``nullable=True``：

   - ``evidence_objects.refutes`` / ``assumptions`` / ``quality_flags`` /
     ``recommended_next_questions``  (stage 2/3 ``add_column`` 都给 ``nullable=True``)
   - ``blackboard_snapshots.updated_at``  (stage 1 baseline)

为什么写成"alignment forward-only" 而不是回头改老迁移
------------------------------------------------------
直接改已发布的 stage 1-7 迁移会让线上数据库（已经 upgrade 到 0008）找不到匹配的
``alembic_version``，且修旧迁移的 ``downgrade()`` 也会断链。一份独立的 forward
对齐迁移更稳健 —— 老库只需多跑一步 0009，新库一次性 upgrade head 也得到与模型
一致的 schema。

为什么 SQLite + ``batch_alter_table``
-------------------------------------
SQLite 不支持 ``ALTER COLUMN`` 改 nullable，必须靠 ``op.batch_alter_table`` 让
alembic 重建临时表 + 拷贝数据。对线上 SQLite（``stage1.db``）已有 NULL 行，先
``UPDATE ... SET col = '[]'``（JSON 列默认空数组）/ ``CURRENT_TIMESTAMP``
（updated_at）回填占位值，再改 NOT NULL，避免 batch 重建时违反新约束。Postgres
本身支持 ``ALTER TABLE ALTER COLUMN``，alembic 会自动选直接 ALTER 路径。
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260428_0009"
down_revision = "20260427_0008"
branch_labels = None
depends_on = None


# 历史 stage 1-7 漏写的索引（顺序按 stage 升序，方便 review）。
_MISSING_INDICES: list[tuple[str, str, list[str]]] = [
    ("ix_theoretical_references_signal_id", "theoretical_references", ["signal_id"]),
    ("ix_reports_agent_run_id", "reports", ["agent_run_id"]),
    ("ix_reports_parent_report_id", "reports", ["parent_report_id"]),
    ("ix_report_sections_section_type", "report_sections", ["section_type"]),
    ("ix_report_claims_claim_type", "report_claims", ["claim_type"]),
    ("ix_report_claims_validation_status", "report_claims", ["validation_status"]),
    ("ix_report_validations_status", "report_validations", ["status"]),
    ("ix_report_exports_format", "report_exports", ["format"]),
    ("ix_human_reviews_status", "human_reviews", ["status"]),
    ("ix_review_comments_report_id", "review_comments", ["report_id"]),
    ("ix_report_audit_logs_review_id", "report_audit_logs", ["review_id"]),
]

# evidence_objects 4 个 JSON 列：模型 default=list，drift 修成 NOT NULL。
_EVIDENCE_NOT_NULL_JSON_COLUMNS = [
    "refutes",
    "assumptions",
    "quality_flags",
    "recommended_next_questions",
]


def upgrade() -> None:
    # 1) 补漏写的索引（11 个）
    for index_name, table_name, columns in _MISSING_INDICES:
        op.create_index(index_name, table_name, columns)

    bind = op.get_bind()

    # 2a) evidence_objects: 给 4 个 JSON 列回填空数组、再改 NOT NULL
    for column in _EVIDENCE_NOT_NULL_JSON_COLUMNS:
        bind.execute(
            sa.text(
                f"UPDATE evidence_objects SET {column} = '[]' "
                f"WHERE {column} IS NULL"
            )
        )
    with op.batch_alter_table("evidence_objects") as batch:
        for column in _EVIDENCE_NOT_NULL_JSON_COLUMNS:
            batch.alter_column(column, existing_type=sa.JSON(), nullable=False)

    # 2b) blackboard_snapshots.updated_at: 回填 CURRENT_TIMESTAMP，再改 NOT NULL
    bind.execute(
        sa.text(
            "UPDATE blackboard_snapshots SET updated_at = CURRENT_TIMESTAMP "
            "WHERE updated_at IS NULL"
        )
    )
    with op.batch_alter_table("blackboard_snapshots") as batch:
        batch.alter_column("updated_at", existing_type=sa.DateTime(), nullable=False)


def downgrade() -> None:
    # 反向：先撤 NOT NULL（让 batch 重建表回到 nullable=True），再删索引
    with op.batch_alter_table("blackboard_snapshots") as batch:
        batch.alter_column("updated_at", existing_type=sa.DateTime(), nullable=True)
    with op.batch_alter_table("evidence_objects") as batch:
        for column in _EVIDENCE_NOT_NULL_JSON_COLUMNS:
            batch.alter_column(column, existing_type=sa.JSON(), nullable=True)

    for index_name, table_name, _ in reversed(_MISSING_INDICES):
        op.drop_index(index_name, table_name=table_name)
