from __future__ import annotations

from pydantic import BaseModel, Field


class DashboardCard(BaseModel):
    title: str
    body: str = ""
    severity: str | None = None
    metadata: dict[str, object] = Field(default_factory=dict)


class DashboardSnapshot(BaseModel):
    session_id: str
    agent_run_id: str | None = None
    report_id: str | None = None

    cards: list[DashboardCard] = Field(default_factory=list)
    latest_warnings: list[str] = Field(default_factory=list)
