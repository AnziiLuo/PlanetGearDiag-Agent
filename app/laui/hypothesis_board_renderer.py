from __future__ import annotations

from typing import Any


def render_hypothesis_board(top_hypotheses: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if not top_hypotheses:
        return []
    rendered: list[dict[str, Any]] = []
    for hyp in top_hypotheses:
        if not hyp:
            continue
        rendered.append(
            {
                "hypothesis_id": hyp.get("hypothesis_id"),
                "name": hyp.get("name"),
                "score": float(hyp.get("current_score", 0.0)),
                "confidence_level": hyp.get("confidence_level"),
                "supporting_count": len(hyp.get("supporting_evidence_ids", []) or []),
                "contradicting_count": len(hyp.get("contradicting_evidence_ids", []) or []),
                "missing_evidence": list(hyp.get("missing_evidence", []) or []),
                "alternatives": list(hyp.get("alternative_explanations", []) or []),
            }
        )
    return rendered
