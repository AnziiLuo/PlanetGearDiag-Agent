"""stage6b NotebookLM tables (notebooks / sources / chats)

Revision ID: 20260426_0007
Revises: 20260426_0006
Create Date: 2026-04-26

阶段 6 PR 6.2：补阶段 6b NotebookLM 后端的 3 张表。NotebookLM 是阶段 6 后期接入
的 RAG 后端，与 ``rag/`` 9 张表平行（不通过 chunks/embeddings 走自己的 source 模型）。
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260426_0007"
down_revision = "20260426_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notebooklm_notebooks",
        sa.Column("notebook_id", sa.String(length=128), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=True),
        sa.Column("source_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("ttl_expires_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_notebooklm_notebooks_session_id", "notebooklm_notebooks", ["session_id"])

    op.create_table(
        "notebooklm_sources",
        sa.Column("source_id", sa.String(length=128), primary_key=True),
        sa.Column("notebook_id", sa.String(length=128), sa.ForeignKey("notebooklm_notebooks.notebook_id"), nullable=False),
        sa.Column("document_id", sa.String(length=64), sa.ForeignKey("documents.document_id"), nullable=False),
        sa.Column("source_kind", sa.String(length=16), nullable=False),
        sa.Column("original_uri", sa.Text(), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("upload_status", sa.String(length=16), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_notebooklm_sources_notebook_id", "notebooklm_sources", ["notebook_id"])
    op.create_index("ix_notebooklm_sources_document_id", "notebooklm_sources", ["document_id"])

    op.create_table(
        "notebooklm_chats",
        sa.Column("chat_id", sa.String(length=64), primary_key=True),
        sa.Column("thread_id", sa.String(length=128), nullable=True),
        sa.Column("notebook_id", sa.String(length=128), sa.ForeignKey("notebooklm_notebooks.notebook_id"), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=True),
        sa.Column("agent_run_id", sa.String(length=64), nullable=True),
        sa.Column("agent_step_id", sa.String(length=64), nullable=True),
        sa.Column("purpose", sa.String(length=64), nullable=False),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("queried_source_ids", sa.JSON(), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("inline_citations", sa.JSON(), nullable=False),
        sa.Column("pseudo_chunk_ids", sa.JSON(), nullable=False),
        sa.Column("cache_hit", sa.Boolean(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_notebooklm_chats_thread_id", "notebooklm_chats", ["thread_id"])
    op.create_index("ix_notebooklm_chats_notebook_id", "notebooklm_chats", ["notebook_id"])
    op.create_index("ix_notebooklm_chats_session_id", "notebooklm_chats", ["session_id"])


def downgrade() -> None:
    op.drop_index("ix_notebooklm_chats_session_id", table_name="notebooklm_chats")
    op.drop_index("ix_notebooklm_chats_notebook_id", table_name="notebooklm_chats")
    op.drop_index("ix_notebooklm_chats_thread_id", table_name="notebooklm_chats")
    op.drop_table("notebooklm_chats")

    op.drop_index("ix_notebooklm_sources_document_id", table_name="notebooklm_sources")
    op.drop_index("ix_notebooklm_sources_notebook_id", table_name="notebooklm_sources")
    op.drop_table("notebooklm_sources")

    op.drop_index("ix_notebooklm_notebooks_session_id", table_name="notebooklm_notebooks")
    op.drop_table("notebooklm_notebooks")
