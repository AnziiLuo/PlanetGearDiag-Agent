"""stage6 RAG tables (documents / chunks / cards / embeddings / retrieval / claims / citations / verifications)

Revision ID: 20260426_0006
Revises: 20260425_0005
Create Date: 2026-04-26

阶段 6 PR 6.2：补阶段 6 RAG 子系统的 9 张表迁移（``alembic模块分析与修改.md`` §2.2
列出的 12 张缺失 RAG 表中除 NotebookLM 3 张外的部分；NotebookLM 在
``20260426_0007_stage6b_notebooklm.py``）。
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260426_0006"
down_revision = "20260425_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("document_id", sa.String(length=64), primary_key=True),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_uri", sa.Text(), nullable=False),
        sa.Column("file_hash", sa.String(length=128), nullable=False),
        sa.Column("document_type", sa.String(length=64), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("parse_status", sa.String(length=32), nullable=False),
        sa.Column("chunk_status", sa.String(length=32), nullable=False),
        sa.Column("embedding_status", sa.String(length=32), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_documents_file_hash", "documents", ["file_hash"])

    op.create_table(
        "document_chunks",
        sa.Column("chunk_id", sa.String(length=64), primary_key=True),
        sa.Column("document_id", sa.String(length=64), sa.ForeignKey("documents.document_id"), nullable=False),
        sa.Column("chunk_type", sa.String(length=32), nullable=False),
        sa.Column("section_title", sa.String(length=512), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=True),
        sa.Column("page_start", sa.Integer(), nullable=True),
        sa.Column("page_end", sa.Integer(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("embedding_id", sa.String(length=64), nullable=True),
        sa.Column("bm25_indexed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])

    op.create_table(
        "knowledge_cards",
        sa.Column("card_id", sa.String(length=64), primary_key=True),
        sa.Column("card_type", sa.String(length=64), nullable=False),
        sa.Column("document_id", sa.String(length=64), sa.ForeignKey("documents.document_id"), nullable=True),
        sa.Column("title_or_name", sa.String(length=512), nullable=False),
        sa.Column("card_json", sa.JSON(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_knowledge_cards_card_type", "knowledge_cards", ["card_type"])
    op.create_index("ix_knowledge_cards_document_id", "knowledge_cards", ["document_id"])

    op.create_table(
        "embeddings",
        sa.Column("embedding_id", sa.String(length=64), primary_key=True),
        sa.Column("item_type", sa.String(length=32), nullable=False),
        sa.Column("item_id", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("dim", sa.Integer(), nullable=False),
        sa.Column("embedding_json", sa.JSON(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_embeddings_item_type", "embeddings", ["item_type"])
    op.create_index("ix_embeddings_item_id", "embeddings", ["item_id"])

    op.create_table(
        "retrieval_queries",
        sa.Column("query_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), nullable=True),
        sa.Column("agent_run_id", sa.String(length=64), nullable=True),
        sa.Column("agent_step_id", sa.String(length=64), nullable=True),
        sa.Column("purpose", sa.String(length=64), nullable=False),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("expanded_queries_json", sa.JSON(), nullable=False),
        sa.Column("metadata_filters_json", sa.JSON(), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_retrieval_queries_session_id", "retrieval_queries", ["session_id"])
    op.create_index("ix_retrieval_queries_agent_run_id", "retrieval_queries", ["agent_run_id"])

    op.create_table(
        "retrieval_results",
        sa.Column("result_id", sa.String(length=64), primary_key=True),
        sa.Column("query_id", sa.String(length=64), sa.ForeignKey("retrieval_queries.query_id"), nullable=False),
        sa.Column("purpose", sa.String(length=64), nullable=False),
        sa.Column("retrieval_mode", sa.String(length=32), nullable=False),
        sa.Column("items_json", sa.JSON(), nullable=False),
        sa.Column("warnings_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_retrieval_results_query_id", "retrieval_results", ["query_id"])

    op.create_table(
        "rag_claims",
        sa.Column("rag_claim_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), nullable=True),
        sa.Column("agent_run_id", sa.String(length=64), nullable=True),
        sa.Column("agent_step_id", sa.String(length=64), nullable=True),
        sa.Column("claim_type", sa.String(length=64), nullable=False),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("claim_json", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_rag_claims_session_id", "rag_claims", ["session_id"])
    op.create_index("ix_rag_claims_agent_run_id", "rag_claims", ["agent_run_id"])
    op.create_index("ix_rag_claims_claim_type", "rag_claims", ["claim_type"])

    op.create_table(
        "citations",
        sa.Column("citation_id", sa.String(length=64), primary_key=True),
        sa.Column("session_id", sa.String(length=64), nullable=True),
        sa.Column("rag_claim_id", sa.String(length=64), nullable=True),
        sa.Column("source_document_id", sa.String(length=64), nullable=False),
        sa.Column("source_chunk_id", sa.String(length=64), nullable=True),
        sa.Column("source_card_id", sa.String(length=64), nullable=True),
        sa.Column("citation_json", sa.JSON(), nullable=False),
        sa.Column("citation_context", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_citations_session_id", "citations", ["session_id"])
    op.create_index("ix_citations_rag_claim_id", "citations", ["rag_claim_id"])
    op.create_index("ix_citations_source_document_id", "citations", ["source_document_id"])

    op.create_table(
        "claim_verifications",
        sa.Column("verification_id", sa.String(length=64), primary_key=True),
        sa.Column("rag_claim_id", sa.String(length=64), nullable=True),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("supporting_source_ids", sa.JSON(), nullable=False),
        sa.Column("contradicting_source_ids", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_claim_verifications_rag_claim_id", "claim_verifications", ["rag_claim_id"])
    op.create_index("ix_claim_verifications_status", "claim_verifications", ["status"])


def downgrade() -> None:
    op.drop_index("ix_claim_verifications_status", table_name="claim_verifications")
    op.drop_index("ix_claim_verifications_rag_claim_id", table_name="claim_verifications")
    op.drop_table("claim_verifications")

    op.drop_index("ix_citations_source_document_id", table_name="citations")
    op.drop_index("ix_citations_rag_claim_id", table_name="citations")
    op.drop_index("ix_citations_session_id", table_name="citations")
    op.drop_table("citations")

    op.drop_index("ix_rag_claims_claim_type", table_name="rag_claims")
    op.drop_index("ix_rag_claims_agent_run_id", table_name="rag_claims")
    op.drop_index("ix_rag_claims_session_id", table_name="rag_claims")
    op.drop_table("rag_claims")

    op.drop_index("ix_retrieval_results_query_id", table_name="retrieval_results")
    op.drop_table("retrieval_results")

    op.drop_index("ix_retrieval_queries_agent_run_id", table_name="retrieval_queries")
    op.drop_index("ix_retrieval_queries_session_id", table_name="retrieval_queries")
    op.drop_table("retrieval_queries")

    op.drop_index("ix_embeddings_item_id", table_name="embeddings")
    op.drop_index("ix_embeddings_item_type", table_name="embeddings")
    op.drop_table("embeddings")

    op.drop_index("ix_knowledge_cards_document_id", table_name="knowledge_cards")
    op.drop_index("ix_knowledge_cards_card_type", table_name="knowledge_cards")
    op.drop_table("knowledge_cards")

    op.drop_index("ix_document_chunks_document_id", table_name="document_chunks")
    op.drop_table("document_chunks")

    op.drop_index("ix_documents_file_hash", table_name="documents")
    op.drop_table("documents")
