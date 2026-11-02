from __future__ import annotations

from typing import Any

from app.laui.figure_selector import group_by_section
from app.laui.plot_registry import label_for


def build_report_figure_manifest(
    artifacts: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    grouped = group_by_section(artifacts)
    manifest: list[dict[str, Any]] = []
    for section, items in grouped.items():
        for art in items:
            manifest.append(
                {
                    "artifact_id": art.get("artifact_id"),
                    "artifact_type": art.get("artifact_type"),
                    "uri": art.get("uri"),
                    "label": label_for(art.get("artifact_type") or ""),
                    "section": section,
                }
            )
    return manifest
