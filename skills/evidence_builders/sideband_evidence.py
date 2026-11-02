"""阶段 3：边带证据 builder（``sideband_evidence``）。

服务于：``gmf_sideband_detector``（含历史 sideband_symmetry/interval estimator 的合并能力）。

阶段 3 立场：
- GMF 边带可能来自正常行星齿轮的传递路径调制 + 载荷波动 + 真故障调制；
- ``does_not_prove`` 必含 ``specific_planet_gear_fault`` / ``sun_gear_fault`` /
  ``ring_gear_fault`` / ``fault_severity``；
- 边带证据需要 envelope / order / TSA 多模态交叉验证后才能定位。
"""
from __future__ import annotations

from typing import Any

from schemas.evidence_schema import EvidenceObject
from skills.base_skill import SkillExecutionContext
from skills.evidence_builders.common import build_evidence


_DEFAULT_DOES_NOT_PROVE = [
    "specific_planet_gear_fault",
    "sun_gear_fault",
    "ring_gear_fault",
    "fault_severity",
]
_DEFAULT_LIMITATIONS = [
    "GMF sidebands may arise from normal planetary transfer-path modulation or load variation.",
    "Component localization requires additional evidence (envelope / order-domain / TSA).",
]


def build_sideband_evidence(
    context: SkillExecutionContext,
    method: str,
    observed: dict[str, Any],
    *,
    evidence_type: str = "gmf_sideband_pattern",
    support_hypothesis: str = "mesh_related_modulation_observed",
    support_strength: float = 0.6,
    extra_limitations: list[str] | None = None,
    recommended_next_questions: list[str] | None = None,
) -> EvidenceObject:
    """生成边带 evidence。

    阶段 3 推荐 ``support_strength`` 在 [0.4, 0.75] 区间，根据
    ``observed["combined_score"]`` 决定。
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
            "Does cepstrum analysis confirm repeated sideband spacing?",
            "Does the same spacing persist in order-domain analysis?",
            "Does envelope spectrum show matching repetition frequency?",
        ],
    )
