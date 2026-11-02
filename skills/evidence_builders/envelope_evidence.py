"""阶段 3：包络证据 builder（``envelope_evidence``）。

服务于 ``skills/envelope/*``：``envelope_spectrum`` (含 squared=True 模式)、
``spectral_kurtosis``、``fast_kurtogram``、``hilbert_envelope``、``resonance_demodulation``。

阶段 3 立场：
- 包络谱依赖解调频带选择；选带方法 (spectral_kurtosis / kurtogram / 用户输入)
  必须显式记录在 ``observed["selected_band"]`` 与 ``observed["band_source"]``；
- ``does_not_prove`` 必含 ``planet_gear_fault`` / ``sun_gear_fault`` / ``ring_gear_fault``；
- 变速场景下 ordinary envelope_spectrum 仅作辅助，主证据应来自 order_envelope_spectrum。
"""
from __future__ import annotations

from typing import Any

from schemas.evidence_schema import EvidenceObject
from skills.base_skill import SkillExecutionContext
from skills.evidence_builders.common import build_evidence


_DEFAULT_DOES_NOT_PROVE = [
    "planet_gear_fault",
    "sun_gear_fault",
    "ring_gear_fault",
    "fault_severity",
]
_DEFAULT_LIMITATIONS = [
    "Envelope spectrum depends strongly on the selected demodulation band.",
    "Periodic envelope peaks may also arise from bearing faults or non-gear impacts.",
    "Under variable speed, ordinary envelope spectrum smears peaks—prefer order-envelope.",
]


def build_envelope_evidence(
    context: SkillExecutionContext,
    method: str,
    observed: dict[str, Any],
    *,
    evidence_type: str = "envelope_periodic_impulse",
    support_hypothesis: str = "periodic_impulses_observed",
    support_strength: float = 0.7,
    extra_limitations: list[str] | None = None,
    recommended_next_questions: list[str] | None = None,
) -> EvidenceObject:
    """生成包络 evidence。"""
    limitations = list(_DEFAULT_LIMITATIONS)
    if extra_limitations:
        limitations.extend(extra_limitations)
    return build_evidence(
        context=context,
        evidence_type=evidence_type,
        method=method,
        observed=observed,
        support_hypothesis=support_hypothesis,
        support_strength=support_strength,
        does_not_prove=list(_DEFAULT_DOES_NOT_PROVE),
        limitations=limitations,
        recommended_next_questions=recommended_next_questions or [
            "Does peak-to-theory matching link the dominant envelope peak to carrier or planet-pass references?",
            "Does the same repetition appear in the order-envelope spectrum?",
            "Is the same pattern observed across other usable segments?",
        ],
    )
