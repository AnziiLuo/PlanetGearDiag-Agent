from __future__ import annotations

from typing import Any


def render_tool_trace(tool_calls: list[dict[str, Any]] | None, max_items: int = 30) -> list[dict[str, Any]]:
    if not tool_calls:
        return []
    rendered: list[dict[str, Any]] = []
    for tc in tool_calls[:max_items]:
        if not tc:
            continue
        rendered.append(
            {
                "tool_call_id": tc.get("tool_call_id"),
                "skill_name": tc.get("skill_name"),
                "diagnostic_question": tc.get("diagnostic_question"),
                "status": tc.get("status"),
                "created_at": tc.get("created_at"),
            }
        )
    return rendered
