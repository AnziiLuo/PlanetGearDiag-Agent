"""阶段 3：TSA 证据 builder（``tsa_evidence``）。

服务于 ``skills/tsa/*``：``shaft_tsa``、``gearmesh_tsa``、``residual_signal``、
``difference_signal``、``tsa_indicator_extractor``。

阶段 3 立场：
- TSA 是 *相对于某个同步参考* 的平均结果；reference / cycle_count /
  samples_per_cycle 必须明示；
- ``does_not_prove`` 必含 ``gear_fault`` / ``planet_gear_fault``；
- cycle_count < 2 时 evidence.support_strength 必须 ≤ 0.2，避免误把空结果当证据。
"""
from __future__ import annotations

from typing import Any

from schemas.evidence_schema import EvidenceObject
from skills.base_skill import SkillExecutionContext
from skills.evidence_builders.common import build_evidence


_DEFAULT_DOES_NOT_PROVE = ["gear_fault", "planet_gear_fault", "fault_severity"]
_DEFAULT_LIMITATIONS = [
    "TSA is reference-dependent; results must include sync reference.",
    "Planetary gear faults may require planetary-specific TSA / vibration separation.",
    "Residual TSA highlights non-synchronous structure but does not localize a component.",
]


def build_tsa_evidence(
    context: SkillExecutionContext,
    method: str,
    observed: dict[str, Any],
    *,
    evidence_type: str = "synchronous_average_structure",
    support_hypothesis: str = "synchronous_structure_observed",
    support_strength: float = 0.7,
    extra_limitations: list[str] | None = None,
    recommended_next_questions: list[str] | None = None,
) -> EvidenceObject:
    """生成 TSA evidence。"""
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
            "Should residual TSA indicators be compared across segments?",
            "Should the same sync reference be tested with order-envelope analysis?",
        ],
    )
