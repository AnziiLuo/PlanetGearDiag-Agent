from __future__ import annotations

from core.ids import new_evidence_id
from dsp.cyclostationary import cyclic_autocorrelation_summary
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    build_analysis_result,
    build_plot_artifact,
    finalize_skill_result,
    load_selected_signal,
)


# 弱周期性阈值：peak_correlation 低于此值时反驳脉冲性故障（齿轮/轴承局部故障）。
# 取 0.15 是工程经验值：0.1 以下基本是噪声/无周期，0.2 以上算可见周期，
# 0.15 是中间分界线 — 给一档"不是 outright 0 但已经弱到反驳脉冲性故障"。
_WEAK_PERIODICITY_THRESHOLD = 0.15

# strength 上限：单一证据不应给出过高置信，避免单点定位。
_STRENGTH_CAP = 0.85


class CyclicAutocorrelationSkill(BaseSkill):
    """循环自相关 / 包络周期性 triage skill.

    输出双向 evidence：
    - peak_correlation 强（≥ threshold） → supports 4 类 gear/bearing local fault
      （周期性调制是这些故障的共同 footprint）
    - peak_correlation 弱（< threshold） → refutes planet_gear_local_fault /
      planet_bearing_fault（脉冲性故障必然有周期性，没周期就反驳）
    """

    action_card = SkillActionCard(
        name="cyclic_autocorrelation",
        description="Estimate periodic modulation strength via FFT-based (envelope or cyclic) autocorrelation.",
        diagnostic_intents=["inspect_cyclostationary_modulation", "verify_periodic_impulses"],
        evidence_targets=["cyclostationary_modulation"],
        required_inputs=["signal_selection"],
        outputs=["cyclic_autocorrelation_summary"],
        does_not_prove=["specific_fault_location", "fault_severity", "root_cause"],
        typical_failure_modes=["short_signal", "aliasing", "dominant_external_periodicity"],
        recommended_followups=["gmf_sideband_detector", "cepstrum_analysis", "order_envelope_spectrum"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        cyclic_frequency = parameters.get("cyclic_frequency_hz")
        summary = cyclic_autocorrelation_summary(
            data,
            signal.sampling_rate_hz,
            max_lag_sec=float(parameters.get("max_lag_sec", 0.2)),
            cyclic_frequency_hz=float(cyclic_frequency) if cyclic_frequency is not None else None,
        )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Inspect cyclic autocorrelation")),
            summary,
        )
        artifact = build_plot_artifact(
            analysis,
            "cyclic_autocorrelation",
            summary["lag_preview_sec"],
            summary["correlation_preview"],
            "Lag (s)",
            "Normalized correlation",
            f"Cyclic Autocorrelation ({summary.get('mode', 'envelope_autocorr')})",
        )

        peak_corr = abs(float(summary["peak_correlation"]))

        # 双向 evidence 切换：强周期性 supports / 弱周期性 refutes
        # Path A：skill 是唯一计分来源（ontology 不加条目，避免双计）
        if peak_corr >= _WEAK_PERIODICITY_THRESHOLD:
            # 强周期性 → 软支持 4 类 local fault（周期性调制是这些故障的必要条件之一，
            # 但不充分；具体定位仍需 GMF sideband / peak_to_theory_matcher）
            base = min(_STRENGTH_CAP, peak_corr)
            supports = [
                EvidenceSupport(hypothesis="planet_gear_local_fault", support_strength=base * 0.55),
                EvidenceSupport(hypothesis="planet_bearing_fault", support_strength=base * 0.50),
                EvidenceSupport(hypothesis="sun_gear_local_fault", support_strength=base * 0.40),
                EvidenceSupport(hypothesis="ring_gear_local_fault", support_strength=base * 0.40),
            ]
            refutes: list[EvidenceSupport] = []
        else:
            # 弱周期性 → 反驳脉冲性故障（齿轮局部 / 轴承局部）
            # 强度按距阈值的远近线性给：peak_corr=0 → 0.5，peak_corr=0.15 → 0
            supports = []
            refute_strength = float(
                max(0.0, 0.5 * (1.0 - peak_corr / _WEAK_PERIODICITY_THRESHOLD))
            )
            refutes = [
                EvidenceSupport(hypothesis="planet_gear_local_fault", support_strength=refute_strength),
                EvidenceSupport(hypothesis="planet_bearing_fault", support_strength=refute_strength),
                EvidenceSupport(hypothesis="sun_gear_local_fault", support_strength=refute_strength * 0.7),
                EvidenceSupport(hypothesis="ring_gear_local_fault", support_strength=refute_strength * 0.7),
            ]

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="cyclostationary_modulation",
            method=self.action_card.name,
            confidence_hint=peak_corr,
            observed=summary,
            supports=supports,
            refutes=refutes,
            does_not_prove=list(self.action_card.does_not_prove),
            limitations=[
                "This compact estimator is not a full spectral correlation density (SCD).",
                "Periodic modulation can come from load variation, eccentricity, or transfer-path effects, not only gear/bearing faults.",
                "Mode A (no cyclic_frequency_hz) measures envelope autocorrelation, not strict cyclic autocorrelation.",
            ],
            assumptions=[
                "Signal segment is approximately stationary within max_lag_sec window.",
            ],
            quality_flags=[
                "strong_periodicity" if peak_corr >= 0.4
                else ("moderate_periodicity" if peak_corr >= _WEAK_PERIODICITY_THRESHOLD
                      else "weak_or_no_periodicity")
            ],
            recommended_next_questions=[
                "Does GMF sideband spacing match this modulation period?",
                "Does cepstrum confirm the same repetition interval?",
            ],
        )
        return finalize_skill_result(
            {"cyclic_autocorrelation_summary": summary}, analysis, None, [artifact], [evidence]
        )
