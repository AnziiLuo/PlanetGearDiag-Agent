"""add speed_reference to theoretical_references

Revision ID: 20260621_0010
Revises: 20260428_0009
Create Date: 2026-06-21
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260621_0010"
down_revision = "20260428_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "theoretical_references",
        sa.Column("speed_reference", sa.JSON(), nullable=True),
    )
    op.get_bind().execute(
        sa.text("UPDATE theoretical_references SET speed_reference = '{}' WHERE speed_reference IS NULL")
    )
    with op.batch_alter_table("theoretical_references") as batch_op:
        batch_op.alter_column("speed_reference", existing_type=sa.JSON(), nullable=False)


def downgrade() -> None:
    op.drop_column("theoretical_references", "speed_reference")
