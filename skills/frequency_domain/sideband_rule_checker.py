"""skill ``sideband_rule_checker``: Inalpolat–Kahraman 边带阶次合规检查 (PoC改进建议 E4)。

物理: 等间距行星轮系在固定测点上, l 阶啮合谐波周围只允许满足
``(l·Z_r + m) mod N == 0`` 的 ±m×fc 边带 (Inalpolat & Kahraman 2009;
顺序相位机型 Z_r mod N ≠ 0 时 GMF 本身被抑制)。**违规边带** (尤其 m=±1)
是行星轮载荷不均 / 行星级不对称的指纹 —— 两个基准工况的全谱最强峰都是
违规 m=1 线 (5GMF+fc @600rpm, GMF+fc @1200rpm), 此前只能靠 LLM 心算。

E4 补充: 结构判别交给本规则 (相位类型感知), 不用"对称度" —— "对称=正常"
只对 in-phase (Z_r mod N == 0) 机型成立, 对顺序相位机型方向相反
(McFadden & Smith 1985 解释的正是健康行星箱的不对称)。本公式对两类机型
统一成立: in-phase 时 m ≡ 0 mod N 允许, 自动退化为"对称谐波"检验。
"""
from __future__ import annotations

import numpy as np

from core.ids import new_evidence_id
from dsp.peaks import detect_peaks
from dsp.spectral import welch_psd
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    build_analysis_result,
    build_plot_artifact,
    finalize_skill_result,
    load_selected_signal,
)
from skills.planetary_kinematics.gear_config_validator import resolve_gear_config


class SidebandRuleCheckerSkill(BaseSkill):
    action_card = SkillActionCard(
        name="sideband_rule_checker",
        description="Check measured GMF-harmonic sidebands against the Inalpolat-Kahraman phasing rule (l*Zr+m) mod N == 0; violating sideband energy indicates unequal planet load sharing / planet-level asymmetry.",
        diagnostic_intents=["check_sideband_phasing_rule"],
        evidence_targets=["phasing_rule_violation", "phasing_rule_compliant", "phasing_rule_check"],
        required_inputs=["signal_selection"],
        outputs=["rule_check"],
        does_not_prove=["specific_faulted_member", "fault_severity"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        config = resolve_gear_config(context, parameters)
        ring_teeth = int(config.ring_teeth)
        planet_count = int(config.planet_count or 0)
        if planet_count < 2:
            raise ValueError("sideband_rule_checker requires planet_count >= 2")
        reference = context.repositories["theoretical_reference_repository"].get_by_session(context.session_id)
        if reference is None:
            raise ValueError("theoretical reference is required")
        gmf = float(reference.mesh_frequency.value_hz)
        fc = gmf / ring_teeth
        fs = float(signal.sampling_rate_hz)

        target_res = float(parameters.get("target_resolution_hz", 0.1))
        nperseg = min(len(data), 2 ** 18, max(4096, int(fs / max(target_res, 0.01))))
        max_freq = float(parameters.get("max_freq_hz") or min(fs / 2.0 * 0.95, gmf * 12))
        spectrum = welch_psd(data, fs, nperseg=nperseg, overlap=0.5, max_freq_hz=max_freq)
        freqs = np.asarray(spectrum.x_values, dtype=float)
        amps = np.asarray(spectrum.y_values, dtype=float)
        bin_hz = float(freqs[1] - freqs[0]) if freqs.size > 1 else target_res

        peaks = detect_peaks(spectrum.x_values, spectrum.y_values, self.action_card.name, float(np.max(amps)) * 0.001 if amps.size else 0.0)

        max_m = int(parameters.get("max_sideband_order", 12))
        l_max = max(1, int(max_freq / gmf))

        def _collect(gmf_v: float, fc_v: float) -> list[dict]:
            tol = min(max(2 * bin_hz, 0.15 * fc_v), 0.45 * fc_v)
            rows: list[dict] = []
            for p in peaks:
                f = float(p.x_value)
                l = int(round(f / gmf_v))
                if l < 1 or l > l_max:
                    continue
                m = int(round((f - l * gmf_v) / fc_v))
                if abs(m) > max_m:
                    continue
                residual = abs(f - (l * gmf_v + m * fc_v))
                if residual > tol:
                    continue
                rows.append(
                    {
                        "frequency_hz": round(f, 4),
                        "amplitude": float(p.amplitude),
                        "l": l,
                        "m": m,
                        "residual_hz": round(residual, 4),
                        "compliant": (l * ring_teeth + m) % planet_count == 0,
                    }
                )
            return rows

        # 两遍转速精修 (B3 同型): 第一遍名义网格, |m|≤2 强线估 δ, 第二遍 scaled 网格分类。
        first = _collect(gmf, fc)
        scales = [
            row["frequency_hz"] / (row["l"] * gmf + row["m"] * fc)
            for row in sorted(first, key=lambda r: -r["amplitude"])[:8]
            if abs(row["m"]) <= 2 and (row["l"] * gmf + row["m"] * fc) > 0
        ]
        scale = float(np.median(scales)) if len(scales) >= 3 else 1.0
        refined_speed_scale = round(scale, 6) if 2e-4 <= abs(scale - 1.0) <= 0.01 else None
        rows = _collect(gmf * scale, fc * scale) if refined_speed_scale else first

        total_amp = sum(r["amplitude"] for r in rows)
        violating = [r for r in rows if not r["compliant"]]
        violation_energy_ratio = (sum(r["amplitude"] for r in violating) / total_amp) if total_amp > 0 else 0.0
        top_violations = sorted(violating, key=lambda r: -r["amplitude"])[:8]
        gmf_suppressed_expected = ring_teeth % planet_count != 0

        observed = {
            "ring_teeth": ring_teeth,
            "planet_count": planet_count,
            "phasing_type": "sequential" if gmf_suppressed_expected else "in_phase",
            "gmf_hz": round(gmf, 4),
            "carrier_hz": round(fc, 4),
            "refined_speed_scale": refined_speed_scale,
            "frequency_resolution_hz": bin_hz,
            "classified_line_count": len(rows),
            "violation_energy_ratio": round(violation_energy_ratio, 4),
            "top_violations": top_violations,
            "per_center": [
                {
                    "l": l,
                    "lines": [
                        {k: r[k] for k in ("frequency_hz", "m", "amplitude", "compliant")}
                        for r in rows
                        if r["l"] == l
                    ],
                }
                for l in sorted({r["l"] for r in rows})
            ],
        }

        if len(rows) >= 3 and violation_energy_ratio >= float(parameters.get("violation_threshold", 0.25)):
            evidence_type = "phasing_rule_violation"
            # P1-1 后续 (故障诊断分析优化.md 讨论 2026-07-14): 违规边带能量 = 行星间
            # 载荷分配不均 / 行星级不对称的一级指纹 (I&K: 对称相位下应抵消的谐波/边带
            # 出现即各行星贡献不等) —— 路由到专属假设 planet_load_sharing_inequality,
            # 强度随违规能量比线性缩放 (ratio 0.25→0.30, 0.70→0.60, 夹取)。
            # 不再给 planet/sun/carrier/geo 四个互斥假设无差别 +0.30 (P1-1 判别分差教训);
            # 与 phasing_rule_compliant → carrier_modulation_only (+0.20) 构成判别对。
            strength = max(0.30, min(0.60, 0.30 + (violation_energy_ratio - 0.25) / (0.70 - 0.25) * 0.30))
            supports = [
                EvidenceSupport(
                    hypothesis="planet_load_sharing_inequality",
                    support_strength=round(strength, 3),
                ),
            ]
            confidence = 0.8
        elif len(rows) >= 4 and violation_energy_ratio < 0.05:
            evidence_type = "phasing_rule_compliant"
            supports = [EvidenceSupport(hypothesis="carrier_modulation_only", support_strength=0.20)]
            confidence = 0.7
        else:
            evidence_type = "phasing_rule_check"
            supports = []
            confidence = 0.5

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type=evidence_type,
            method=self.action_card.name,
            confidence_hint=confidence,
            observed=observed,
            supports=supports,
            does_not_prove=list(self.action_card.does_not_prove),
            limitations=[
                "Rule assumes equally spaced planets and near-nominal speed; large speed error breaks the m-order grid.",
                "Violating sidebands indicate planet-level asymmetry (unequal load sharing) but do not localize the root member.",
            ],
            assumptions=[
                "Allowed sidebands satisfy (l*Zr + m) mod N == 0 (Inalpolat-Kahraman, equally spaced planets).",
            ],
            recommended_next_questions=[
                "Do envelope fault families (LFCF harmonics) identify which member drives the load asymmetry?"
            ],
        )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Check I&K sideband phasing rule")),
            observed,
        )
        artifact = build_plot_artifact(
            analysis, "phasing_rule_check", spectrum.x_values, spectrum.y_values, "Hz", "PSD", "Sideband Phasing Rule Check"
        )
        # 修法 E (LLM可见性缺口分析): 谱数组进 output → array_stripper 自动 offload 成
        # _tool_outputs/{tool_call_id}.npz, 供 inspect_spectrum 回读 —— 这是全 session
        # 分辨率最高的谱 (target 0.1 Hz), 构件特征间距核查最该查它。
        return finalize_skill_result(
            {
                "rule_check": observed,
                "spectrum": {"x_values": list(spectrum.x_values), "y_values": list(spectrum.y_values)},
            },
            analysis,
            None,
            [artifact],
            [evidence],
        )
