"""阶段 3：按 evidence_type 分组的 evidence builder 入口。

调用方推荐用法（阶段 3 skill 中）::

    from skills.evidence_builders import (
        build_evidence,                    # 通用（来自 common.py）
        build_time_domain_evidence,
        build_spectral_evidence,
        build_sideband_evidence,
        build_envelope_evidence,
        build_order_evidence,
        build_tsa_evidence,
    )

每个分组 builder 在 ``common.build_evidence`` 之上预填了：
- 标准 ``does_not_prove`` 列表；
- 标准 ``limitations`` 文案；
- 推荐的下一步问题。

这样不同 skill 输出的 evidence 在反 over-claim 字段上一致，方便后续
ReportAgent 与 HypothesisAgent 直接消费。
"""
from skills.evidence_builders.common import (
    build_analysis_result,
    build_evidence,
    build_peak_table,
    build_plot_artifact,
    finalize_skill_result,
    load_selected_signal,
)
from skills.evidence_builders.envelope_evidence import build_envelope_evidence
from skills.evidence_builders.order_evidence import build_order_evidence
from skills.evidence_builders.sideband_evidence import build_sideband_evidence
from skills.evidence_builders.spectral_evidence import build_spectral_evidence
from skills.evidence_builders.time_domain_evidence import build_time_domain_evidence
from skills.evidence_builders.tsa_evidence import build_tsa_evidence

__all__ = [
    "build_analysis_result",
    "build_envelope_evidence",
    "build_evidence",
    "build_order_evidence",
    "build_peak_table",
    "build_plot_artifact",
    "build_sideband_evidence",
    "build_spectral_evidence",
    "build_time_domain_evidence",
    "build_tsa_evidence",
    "finalize_skill_result",
    "load_selected_signal",
]
