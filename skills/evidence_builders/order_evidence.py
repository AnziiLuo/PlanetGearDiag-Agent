"""阶段 3：阶次证据 builder（``order_evidence``）。

服务于 ``skills/order_analysis/*``：``tach_preprocessor``、``angular_resampler``、
``order_spectrum``、``order_envelope_spectrum``。

阶段 3 立场：
- 阶次证据依赖 tachometer / phase 质量；tach_quality=poor 时必须降权；
- ``reference_member`` 必填；evidence.observed 必须显式记录；
- ``does_not_prove`` 必含 ``fault_location``：阶次峰本身不能定位故障件。
"""
from __future__ import annotations

from typing import Any

from schemas.evidence_schema import EvidenceObject
from skills.base_skill import SkillExecutionContext
from skills.evidence_builders.common import build_evidence


_DEFAULT_DOES_NOT_PROVE = ["fault_location", "fault_severity"]
_DEFAULT_LIMITATIONS = [
    "Order-domain peaks require reliable tachometer or phase estimation.",
    "GMF order peaks are present in healthy gearboxes; presence alone is not a fault.",
    "Order-envelope analysis still requires band selection justification.",
]


def build_order_evidence(
    context: SkillExecutionContext,
    method: str,
    observed: dict[str, Any],
    *,
    evidence_type: str = "order_domain_peak_family",
    support_hypothesis: str = "speed_related_components_observed",
    support_strength: float = 0.7,
    extra_limitations: list[str] | None = None,
    recommended_next_questions: list[str] | None = None,
) -> EvidenceObject:
    """生成阶次 evidence。

    阶段 3 推荐：``support_strength`` 取决于 ``tach_quality``：
    - tach=good → 0.75；
    - tach=fair → 0.55；
    - tach=poor / nominal_only → 0.35。
    """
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
            "Does order-envelope analysis show impulsive structure at the same reference order?",
            "Does TSA reveal synchronous structure aligned with the same reference member?",
        ],
    )
