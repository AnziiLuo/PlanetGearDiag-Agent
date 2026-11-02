"""``shaft_tsa``：轴同步平均。

立场：
- 把信号按某根轴的转角同步平均，强化与该轴同步的成分；
- 输入：信号 + tach + ``reference_shaft``（input / output / planet 等）；
- 输出：单个旋转周期的 averaged signal + ``cycle_count``；
- evidence_type = ``synchronous_average_structure``；
- ``does_not_prove`` 必含 ``planet_gear_fault``；shaft TSA 对行星不敏感；
- ``cycle_count < 2`` 时 support_strength ≤ 0.2；
- limitations：行星齿轮场景需用 ``gearmesh_tsa`` 或 planetary 专用 TSA。
"""

from __future__ import annotations

from dsp.tsa import shaft_tsa
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_plot_artifact, finalize_skill_result, load_selected_signal


class ShaftTsaSkill(BaseSkill):
    action_card = SkillActionCard(
        name="shaft_tsa",
        description="Compute a simplified shaft-synchronous average.",
        diagnostic_intents=["inspect_synchronous_structure"],
        evidence_targets=["synchronous_average_structure"],
        required_inputs=["signal_selection"],
        outputs=["tsa"],
        does_not_prove=["fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        samples_per_cycle = int(parameters.get("samples_per_cycle", max(int(signal.sampling_rate_hz / 30), 32)))
        result = shaft_tsa(data, samples_per_cycle)
        # C3 (PoC改进建议): 无 tach 时标称转速误差×数千周期 → 累计相位漂移使故障冲击在
        # 平均中去相关, "残差无冲击"很大程度是方法伪影 —— evidence 标记, 且不再作为
        # 释放低冲击 cap 的独立定位依据 (hypothesis_agent 按 tach_based 过滤)。
        tach_based = bool(getattr(signal, "tachometer_available", False))
        observed = {
            "cycle_count": result.cycle_count,
            "samples_per_cycle": result.samples_per_cycle,
            "tach_based": tach_based,
        }
        limitations = ["TSA requires an explicit synchronizing convention and does not by itself identify fault origin."]
        if not tach_based:
            limitations.append(
                "tacholess_smearing_risk: no tachometer — nominal-speed error accumulates over thousands of cycles and decorrelates fault impulses; absence of residual impulsiveness is weak evidence."
            )
        analysis = build_analysis_result(context, signal, selection, self.action_card.name, str(parameters.get("diagnostic_question", "Compute shaft TSA")), observed)
        artifact = build_plot_artifact(analysis, "shaft_tsa", list(range(len(result.averaged_signal))), result.averaged_signal, "sample", "amplitude", "Shaft TSA")
        evidence = build_evidence(
            context,
            "synchronous_average_structure",
            self.action_card.name,
            observed,
            "synchronous_average_available",
            0.74 if tach_based else 0.5,
            self.action_card.does_not_prove,
            limitations,
            ["Should residual TSA indicators be extracted or compared across segments?"],
        )
        return finalize_skill_result({"tsa": result.model_dump(mode="json")}, analysis, None, [artifact], [evidence])
