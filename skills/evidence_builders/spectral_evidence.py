"""阶段 3：频域证据 builder（``spectral_evidence``）。

服务于 ``skills/frequency_domain/*``：``welch_psd``、``cepstrum_analysis``、
``peak_to_theory_matcher``。

阶段 3 立场：
- 频谱峰本身不构成故障证据，仅说明"组件相关频率成分可观察"；
- 变速场景下普通 FFT 评分降权（caller 自行决定 confidence_hint）；
- ``does_not_prove`` 必含 ``gear_fault`` / ``specific_fault_component``。
"""
from __future__ import annotations

from typing import Any

from schemas.evidence_schema import EvidenceObject
from skills.base_skill import SkillExecutionContext
from skills.evidence_builders.common import build_evidence


_DEFAULT_DOES_NOT_PROVE = ["gear_fault", "specific_fault_component", "fault_severity"]
_DEFAULT_LIMITATIONS = [
    "Frequency-domain peaks alone do not identify a faulted member.",
    "Variable speed widens spectral peaks; FFT may be misleading without order analysis.",
]


def build_spectral_evidence(
    context: SkillExecutionContext,
    method: str,
    observed: dict[str, Any],
    *,
    evidence_type: str = "frequency_domain_overview",
    support_hypothesis: str = "frequency_components_observed",
    support_strength: float = 0.7,
    extra_limitations: list[str] | None = None,
    recommended_next_questions: list[str] | None = None,
) -> EvidenceObject:
    """生成频域 evidence。"""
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
            "Do peaks align with theoretical GMF or sideband references?",
            "Does PSD or order-domain analysis confirm these components?",
        ],
    )
