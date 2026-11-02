"""阶段 3：时域证据 builder（``time_domain_evidence``）。

服务于 ``skills/time_domain/*``：``statistical_features``、
``sliding_window_features``、``gear_condition_indicators``。

阶段 3 立场：
- 时域特征只能支持 *冲击倾向* / *能量异常*，不能直接定位故障；
- ``does_not_prove`` 必含 ``gear_fault`` / ``fault_location`` / ``fault_severity``；
- 信号饱和时 kurtosis / crest factor 失真，limitations 需要提示。
"""
from __future__ import annotations

from typing import Any

from schemas.evidence_schema import EvidenceObject
from skills.base_skill import SkillExecutionContext
from skills.evidence_builders.common import build_evidence


# 时域分析的标准 does_not_prove —— 所有 statistical_features 类 evidence 共用
_DEFAULT_DOES_NOT_PROVE = ["gear_fault", "fault_location", "fault_severity"]
# 时域分析的标准限制
_DEFAULT_LIMITATIONS = [
    "Time-domain features alone do not localize a planetary gear component.",
    "Saturation or sensor artifacts can inflate kurtosis and crest factor.",
]


def build_time_domain_evidence(
    context: SkillExecutionContext,
    method: str,
    observed: dict[str, Any],
    *,
    evidence_type: str = "time_domain_impulsiveness",
    support_hypothesis: str = "time_domain_behavior_observed",
    support_strength: float = 0.7,
    extra_limitations: list[str] | None = None,
    recommended_next_questions: list[str] | None = None,
) -> EvidenceObject:
    """生成时域 evidence。

    - ``method`` = skill_name（``statistical_features`` / ``gear_condition_indicators`` 等）；
    - ``observed`` 直接附带特征字典；
    - ``extra_limitations`` 与默认限制合并。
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
            "Do spectral methods reveal mesh-related structure consistent with these statistics?",
        ],
    )
