from __future__ import annotations

from typing import Any

from app.laui.plot_registry import section_for


def _figure_score(art: dict[str, Any], ar_by_id: dict[str, dict[str, Any]]) -> tuple[int, int, int]:
    """H2 (PoC改进建议): 图排序权重 = (类型, family_completeness, matched_reference_count)。

    优先挑"包含 matched family 峰标注"的包络/频谱图 —— 主图应直接支撑定位结论,
    而不是仅按 artifact_type 先来后到。
    """
    art_type = art.get("artifact_type") or ""
    type_score = 2 if ("spectrum" in art_type or "envelope" in art_type) else 0
    summary = (ar_by_id.get(art.get("analysis_result_id") or "") or {}).get("summary") or {}
    if not isinstance(summary, dict):
        summary = {}
    try:
        matched = int(summary.get("matched_reference_count") or summary.get("matched_count") or 0)
    except (TypeError, ValueError):
        matched = 0
    family_completeness = 0
    for fam in summary.get("family_summary") or []:
        if isinstance(fam, dict):
            try:
                family_completeness = max(family_completeness, int(fam.get("family_completeness") or 0))
            except (TypeError, ValueError):
                continue
    return (type_score, family_completeness, matched)


def select_main_figures(
    artifacts: list[dict[str, Any]] | None,
    max_main_figures: int = 8,
    analysis_results: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    if not artifacts:
        return []
    ar_by_id: dict[str, dict[str, Any]] = {}
    for ar in analysis_results or []:
        if isinstance(ar, dict) and ar.get("analysis_result_id"):
            ar_by_id[str(ar["analysis_result_id"])] = ar
    ranked = sorted(
        (art for art in artifacts if art),
        key=lambda art: _figure_score(art, ar_by_id),
        reverse=True,
    )
    return ranked[:max_main_figures]


def group_by_section(artifacts: list[dict[str, Any]] | None) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for art in artifacts or []:
        if not art:
            continue
        section = section_for(art.get("artifact_type") or "")
        grouped.setdefault(section, []).append(art)
    return grouped
