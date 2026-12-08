"""Small additive upgrade for local databases initialized with create_all."""
from sqlalchemy import inspect, text


def ensure_report_language_column(engine) -> None:
    """Preserve existing runs as Chinese when upgrading a local checkout."""
    inspector = inspect(engine)
    if not inspector.has_table("agent_runs"):
        return
    if any(column["name"] == "report_language" for column in inspector.get_columns("agent_runs")):
        return
    with engine.begin() as connection:
        connection.execute(text(
            "ALTER TABLE agent_runs ADD COLUMN report_language VARCHAR(2) NOT NULL DEFAULT 'zh'"
        ))
