from __future__ import annotations

from typing import Any


def build_signal_plot_manifest(
    artifacts: list[dict[str, Any]] | None,
    signal_id: str | None = None,
) -> list[dict[str, Any]]:
    if not artifacts:
        return []
    manifest: list[dict[str, Any]] = []
    for art in artifacts:
        if not art:
            continue
        meta = art.get("metadata_json") or {}
        if signal_id and meta.get("signal_id") != signal_id:
            continue
        manifest.append(
            {
                "artifact_id": art.get("artifact_id"),
                "artifact_type": art.get("artifact_type"),
                "uri": art.get("uri"),
                "signal_id": meta.get("signal_id"),
                "title": meta.get("title"),
            }
        )
    return manifest
