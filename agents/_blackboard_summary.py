"""Shared compact blackboard summary builder.

Used by both ``agents/agent_runtime.py`` (13-step pipeline) and
``agents/agentic_controller.py`` (PoC ReAct loop) so that the
``blackboard_summary`` dict fed to ``ParameterAgent.build_parameter_plan``
contains the same fields in both code paths.

Why this matters: ``BandParameterBuilder`` resolves the envelope demodulation
band via a 5-layer priority chain
(user > spectral_kurtosis > fast_kurtogram > previous_tool_result > unsafe default).
Layers 2/3 look up ``spectral_kurtosis_recommended_band`` /
``fast_kurtogram_best_band`` in the resolver context, which ``ParameterAgent``
flattens from ``blackboard_summary.latest_recommended_bands``.

The PoC controller historically built only ``{session_id, user_goal,
quality_state}`` and **omitted** ``latest_recommended_bands``, so envelope_spectrum
always fell to layer 5 (unsafe default + ``requires_human_confirmation=True``)
even right after fast_kurtogram had produced a recommended band. Routing both
callers through this helper keeps them in sync.
"""
from __future__ import annotations

from typing import Any


def build_compact_blackboard_summary(
    *,
    session,
    blackboard,
    hypotheses,
    evidence_repo,
) -> dict[str, Any]:
    """Construct the compact blackboard view shared by ToolSelector / ParameterAgent.

    Args:
        session: ``DiagnosticSessionRecord`` (needs ``session_id`` and ``user_goal``).
        blackboard: ``BlackboardStateRecord`` or ``None``. Fields read defensively.
        hypotheses: iterable of ``HypothesisRecord``; the top-3 ranked by
            ``current_score`` contribute ``missing_evidence`` and ``top_hypotheses``.
        evidence_repo: ``EvidenceRepository`` instance used to read
            ``latest_recommended_bands`` from prior ``spectral_kurtosis`` /
            ``fast_kurtogram`` evidence rows.

    Returns:
        A flat dict with the schema agreed in PR 1.5 + 1.6:
        ``user_goal / quality_state / theoretical_reference_summary /
        contraindications / usable_segment_ids / missing_evidence /
        existing_evidence_types / latest_recommended_bands / session_id /
        top_hypotheses``.
    """
    ranked = sorted(hypotheses, key=lambda h: h.current_score, reverse=True) if hypotheses else []
    missing: list[str] = []
    for hyp in ranked[:3]:
        missing.extend(hyp.missing_evidence or [])

    latest_recommended_bands: dict[str, dict[str, object]] = {}
    existing_evidence_types: list[str] = []
    try:
        session_evidences = evidence_repo.list_by_session(session.session_id)
    except Exception:  # pragma: no cover - defensive
        session_evidences = []
    if session_evidences:
        existing_evidence_types = list(
            dict.fromkeys(ev.evidence_type for ev in session_evidences if ev.evidence_type)
        )
        for ev in session_evidences:
            method = getattr(ev, "method", "") or ""
            if method not in {"spectral_kurtosis", "fast_kurtogram"}:
                continue
            observed = getattr(ev, "observed", {}) or {}
            rb = observed.get("recommended_band") if isinstance(observed, dict) else None
            if isinstance(rb, dict) and rb.get("low_hz") is not None and rb.get("high_hz") is not None:
                band_entry = {
                    "low_hz": float(rb["low_hz"]),
                    "high_hz": float(rb["high_hz"]),
                    "confidence": float(rb.get("confidence", 0.0) or 0.0),
                }
                # M4: 透传 SK best_score (Antoni 零基线峭度), 供 band variant + mapper 据带冲击性降权。
                bs = observed.get("best_score")
                if isinstance(bs, (int, float)):
                    band_entry["best_score"] = float(bs)
                latest_recommended_bands[method] = band_entry

    theoretical_reference_summary = (
        dict(blackboard.theoretical_reference_summary)
        if blackboard and isinstance(blackboard.theoretical_reference_summary, dict)
        else {}
    )
    if "gmf_hz" not in theoretical_reference_summary and "mesh_frequency_hz" in theoretical_reference_summary:
        theoretical_reference_summary["gmf_hz"] = theoretical_reference_summary.get("mesh_frequency_hz")

    return {
        "user_goal": session.user_goal,
        "quality_state": (blackboard.quality_state if blackboard else {}) or {},
        "theoretical_reference_summary": theoretical_reference_summary,
        "contraindications": (blackboard.contraindications if blackboard else []) or [],
        "usable_segment_ids": (blackboard.usable_segment_ids if blackboard else []) or [],
        "missing_evidence": list(dict.fromkeys(missing)),
        "existing_evidence_types": existing_evidence_types,
        "latest_recommended_bands": latest_recommended_bands,
        "session_id": session.session_id,
        "top_hypotheses": [{"name": h.name, "score": h.current_score} for h in ranked[:3]],
    }
