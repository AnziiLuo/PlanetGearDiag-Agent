"""Small additive upgrade for local databases initialized with create_all."""
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Column, String, inspect


def ensure_report_language_column(engine) -> None:
    """Preserve existing runs as Chinese when upgrading a local checkout."""
    inspector = inspect(engine)
    if not inspector.has_table("agent_runs"):
        return
    if any(column["name"] == "report_language" for column in inspector.get_columns("agent_runs")):
        return
    with engine.begin() as connection:
        Operations(MigrationContext.configure(connection)).add_column(
            "agent_runs", Column("report_language", String(2), nullable=False, server_default="zh")
        )
