"""skill ``baseline_impulsiveness_check``：启动期 baseline 冲击性体检。

定位（deterministic 前置）
---------------------------
本 skill 是 **deterministic 前置**，由 ``start_session_atomic`` 自动触发，
**不在 LLM controller 的 tool 列表里**（不注册到 ``get_skill_registry()``）。

为什么需要它
------------
同一信号多次 LLM 诊断结论漂移的两个根因：
1. ``carrier_modulation_only``（无局部故障的 null 假设）prior=0.08，但运行时若没被
   主动支持就会沉到 0，LLM 根本没机会把它当候选；
2. 全局 kurtosis≈3.0（无冲击）这个客观事实没有确定性规则，被 LLM 随意解读。

本 skill 把"全局低冲击性"确定性地转成证据：给 ``carrier_modulation_only`` 一条
baseline support（让 null 始终在场可比较）。

**P0-3（故障诊断分析优化.md）**：不再对 local fault 发反证边。全局 kurtosis 被强啮合
线能量稀释（实测：sun1200 全局 K=3.03 而共振带内 K=7.71，真实 sun 局部故障在启动期
就被错误罚分）——冲击性反证的职责移交 ``impulsiveness_coverage_check``（P0-2），
用共振带**带内**峭度判定（evidence_type=``band_impulsiveness_assessment``）。

输出 evidence
-------------
- **evidence #1（始终产）**：kurtosis 低/中时 supports ``carrier_modulation_only``
  （强度随 kurtosis 分档）；kurtosis 高或降级时不发 support（carrier 停在 prior，
  不因有冲击迹象或无信息而抬高 null）。

容错
----
读信号 / 算 kurtosis 的整段包在 try/except。失败时 **降级**：仍产 evidence #1
（记录 degraded 观察，但不发 carrier support），**绝不抛错** —— 否则
``start_session_atomic`` 外层 except 会 ``_cleanup_partial`` 把整个 session 回滚删掉。
"""

from __future__ import annotations

import numpy as np

from core.ids import new_evidence_id
from data.preprocessing.signal_reader import SignalReader
from dsp.statistics import statistical_features
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


# 阈值与强度（全局窗时域 kurtosis，高斯白噪声基线≈3.0）。初值，按真实信号 smoke 微调。
_K_LOW = 4.0   # kurtosis ≤ 此值视为"低冲击性" → 支持 null + 弱反证 local fault
_K_HIGH = 5.0  # kurtosis ≥ 此值视为"强冲击性" → 几乎不支持 null（判定让给后续 SK/envelope）

_CONFIDENCE = 0.5           # 全局 kurtosis 是粗指标，confidence_hint 取中低
_CONFIDENCE_DEGRADED = 0.3  # 降级（读信号失败）时更低

# carrier baseline 支持强度。两个评分交互必须一起考虑：
# (1) carrier 有 2 条 default_missing_evidence，一旦获得 support 就触发
#     missing_penalty=0.10（hypothesis_score_calculator），故 support_sum 必须
#     明显 > 0.10 才能真正把 carrier 托起；
# (2) calculate_support_score 对 evidence 自带 supports 做 conf*S*S 缩放，
#     conf=0.5 时 S=0.62 → support≈0.19 → 净分≈0.16（明确领先其余非故障假设）。
_CARRIER_S_LOW = 0.62   # kurtosis 低：强支持 null，carrier 明确领先（净分≈0.16）
_CARRIER_S_MID = 0.50   # 中间带：carrier 略领先（净分≈0.10）
# kurtosis 高 / 降级：不发 carrier support，carrier 停在 prior（在场但不抬高 null）

_LIMITATIONS = [
    "全局 kurtosis 受低频啮合能量稀释；真正的冲击判据应为共振带带通重构后的 kurtosis"
    "（见 impulsiveness_coverage_check / spectral_kurtosis / envelope_spectrum）。",
    "早期局部故障的全局 kurtosis 可能接近高斯基线 3.0，本指标不能单独排除早期故障"
    "——故本 skill 不对 local fault 发反证（P0-3）。",
]
_ASSUMPTIONS = ["基于全长信号第 0 通道的时域统计；高斯白噪声 kurtosis 基线≈3.0。"]
_DOES_NOT_PROVE = ["gear_fault", "fault_severity", "specific_fault_type"]


class BaselineImpulsivenessCheckSkill(BaseSkill):
    action_card = SkillActionCard(
        name="baseline_impulsiveness_check",
        description=(
            "Compute global time-domain kurtosis as a baseline impulsiveness check; "
            "anchors the carrier_modulation_only null hypothesis. Does NOT refute "
            "local-fault hypotheses (global kurtosis is diluted by mesh-line energy; "
            "band-level refutation is handled by impulsiveness_coverage_check)."
        ),
        diagnostic_intents=["assess_baseline_impulsiveness", "anchor_null_hypothesis"],
        evidence_targets=["baseline_impulsiveness"],
        required_inputs=[],
        outputs=["baseline_impulsiveness"],
        does_not_prove=_DOES_NOT_PROVE,
        recommended_followups=[],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        kurtosis: float | None = None
        observed: dict[str, object]
        degraded = False
        try:
            if not context.signal_ids:
                raise ValueError("no signal_ids associated with this session")
            signal = context.repositories["signal_repository"].get(context.signal_ids[0])
            if signal is None:
                raise ValueError(f"signal not found: {context.signal_ids[0]}")
            object_store = context.repositories["object_store"]
            data = np.asarray(SignalReader(object_store).read(signal.file_uri), dtype=float)
            channel0 = data[:, 0] if data.ndim > 1 else data
            feats = statistical_features(channel0)
            kurtosis = feats["kurtosis"]
            observed = {
                "kurtosis": kurtosis,
                "crest_factor": feats["crest_factor"],
                "rms": feats["rms"],
                "kurtosis_low_threshold": _K_LOW,
                "kurtosis_high_threshold": _K_HIGH,
            }
        except Exception as exc:  # noqa: BLE001 — 前置不能抛错，否则整个 session 被回滚
            degraded = True
            observed = {"kurtosis": None, "degraded": True, "reason": str(exc)}

        # ---- 决定 carrier 支持强度与冲击性分档 ----
        # carrier_strength=None 表示不发 support（carrier 停在 prior）：
        # 高冲击（有故障迹象）或降级（无信息）时都不应抬高 null 假设。
        if degraded:
            carrier_strength = None
            band = "unknown"
            confidence = _CONFIDENCE_DEGRADED
        elif kurtosis <= _K_LOW:
            carrier_strength = _CARRIER_S_LOW
            band = "low"
            confidence = _CONFIDENCE
        elif kurtosis >= _K_HIGH:
            carrier_strength = None
            band = "high"
            confidence = _CONFIDENCE
        else:
            carrier_strength = _CARRIER_S_MID
            band = "moderate"
            confidence = _CONFIDENCE
        observed["impulsiveness_band"] = band

        evidences: list[EvidenceObject] = []

        # ---- evidence #1：carrier_modulation_only baseline support（始终产）----
        evidences.append(
            EvidenceObject(
                evidence_id=new_evidence_id(),
                session_id=context.session_id,
                evidence_type="baseline_impulsiveness",
                method=self.action_card.name,
                confidence_hint=confidence,
                observed=observed,
                supports=(
                    [
                        EvidenceSupport(
                            hypothesis="carrier_modulation_only",
                            support_strength=carrier_strength,
                        )
                    ]
                    if carrier_strength is not None
                    else []
                ),
                refutes=[],
                does_not_prove=_DOES_NOT_PROVE,
                limitations=_LIMITATIONS,
                assumptions=_ASSUMPTIONS,
                quality_flags=[f"impulsiveness_{band}"]
                + (["degraded_signal_read"] if degraded else []),
                recommended_next_questions=(
                    ["信号读取失败，请确认 file_uri 与文件可用性。"]
                    if degraded
                    else ["共振带带通重构后的 kurtosis 是否同样偏低？(spectral_kurtosis / envelope_spectrum)"]
                ),
            )
        )

        # ---- P0-3：不再产 evidence #2（对 local fault 的弱反证）----
        # 全局 kurtosis 被啮合线能量稀释，不构成局部故障反证；带内峭度反证见
        # impulsiveness_coverage_check（evidence_type=band_impulsiveness_assessment）。

        return SkillResult(output={"baseline_impulsiveness": observed}, evidences=evidences)
