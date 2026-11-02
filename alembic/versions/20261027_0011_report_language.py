"""Persist the report language selected before starting a diagnostic run."""
from alembic import op
import sqlalchemy as sa

revision = "20261027_0011"
down_revision = "20260621_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_runs", sa.Column("report_language", sa.String(2), nullable=False, server_default="zh"))


def downgrade() -> None:
    op.drop_column("agent_runs", "report_language")
