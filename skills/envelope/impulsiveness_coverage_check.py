"""skill ``impulsiveness_coverage_check``：解调覆盖检查（P0-2，故障诊断分析优化.md）。

为什么需要它
------------
``spectral_recon`` 只做 PSD 峰归类 —— **宽带冲击不形成离散峰，对它不可见**。
S5 事故：6950–7450 Hz 带内峭度 7.71（真实 sun 局部故障共振带），但该带从未被
解调，f_srel 特征线从未进入证据链，系统判成"平滑几何偏差"。

行为
----
1. 全 Nyquist 分带峭度扫描（500/1000/2000 Hz 三种带宽，Butterworth 带通 +
   时域 kurtosis，用前 40 s 控制成本）；
2. 产 evidence ``band_impulsiveness_assessment``：
   - ``max_band_kurtosis`` / ``max_band`` / ``impulsive_bands``（K ≥ 4.5 的带，
     供 finalize 一致性闸对照包络覆盖 —— 存在未解调冲击带时禁止收敛到
     平滑/良性类结论）；
   - ``max_band_kurtosis ≤ 3.5``（全频段无冲击）时对 4 类局部故障发弱反证
     （P0-3 承诺的带内峭度反驳路径；mapper 层再 ×0.5 对称弱化）；
   - ``_has_low_impulsiveness``（hypothesis_agent）读 ``max_band_kurtosis``
     覆盖全局峭度判定（≥4.5 → 非低冲击；≤3.5 → 低冲击）。

与 fast_kurtogram 的关系
------------------------
kurtogram 用 STFT 谱峭度选"最优"解调带；本 skill 用时域带通峭度做**覆盖审计**
（哪些带有冲击、是否都被解调过），两者互补，阈值体系独立。
"""

from __future__ import annotations

import numpy as np
from scipy.signal import butter, filtfilt

from core.ids import new_evidence_id
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    build_analysis_result,
    finalize_skill_result,
    load_selected_signal,
)

_BANDWIDTHS_HZ = (500.0, 1000.0, 2000.0)
_SCAN_SECONDS = 40.0
_MIN_LOW_HZ = 200.0        # 调制线区以下不扫（与 fast_kurtogram 退化带下限一致量级）
_IMPULSIVE_K = 4.5         # 带内 K ≥ 此值 = 冲击带（须被解调覆盖）
_QUIET_K = 3.5             # 全部带 K ≤ 此值 = 全频段无冲击 → 弱反证局部故障
_FAULT_REFUTE_STRENGTH: dict[str, float] = {
    "sun_gear_local_fault": 0.20,
    "ring_gear_local_fault": 0.20,
    "planet_gear_local_fault": 0.20,
    "planet_bearing_fault": 0.15,
}
_DOES_NOT_PROVE = ["fault_present", "fault_location", "fault_severity"]


def _band_kurtosis(x: np.ndarray, fs: float, low: float, high: float) -> float | None:
    nyq = fs / 2.0
    if low <= 0 or high >= nyq or high - low < 10.0:
        return None
    try:
        b, a = butter(4, [low / nyq, high / nyq], "bandpass")
        xb = filtfilt(b, a, x)
    except Exception:  # noqa: BLE001 — 个别带滤波数值问题直接跳过
        return None
    m2 = float(np.mean(xb**2))
    if m2 <= 0:
        return None
    return float(np.mean(xb**4) / (m2**2))


class ImpulsivenessCoverageCheckSkill(BaseSkill):
    action_card = SkillActionCard(
        name="impulsiveness_coverage_check",
        description=(
            "Full-Nyquist band-kurtosis scan (500/1000/2000 Hz widths). Reports every "
            "impulsive band (K>=4.5) so the finalize consistency gate can verify each "
            "was covered by an envelope demodulation; broadband impulses are invisible "
            "to spectral_recon peak classification. When no band exceeds K=3.5, weakly "
            "refutes local-fault hypotheses (band-level impulsiveness baseline)."
        ),
        diagnostic_intents=["audit_demodulation_coverage", "assess_band_impulsiveness"],
        evidence_targets=["band_impulsiveness_assessment"],
        required_inputs=["signal_selection"],
        outputs=["band_impulsiveness"],
        does_not_prove=_DOES_NOT_PROVE,
        recommended_followups=["envelope_spectrum"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        fs = float(signal.sampling_rate_hz)
        x = np.asarray(data, dtype=float)
        if x.ndim > 1:
            x = x[:, 0]
        n_scan = min(len(x), int(_SCAN_SECONDS * fs))
        x = x[:n_scan]

        nyq = fs / 2.0
        rows: list[dict[str, float]] = []
        for bw in _BANDWIDTHS_HZ:
            lows = np.arange(_MIN_LOW_HZ, nyq - bw, bw / 2.0)
            for lo in lows:
                k = _band_kurtosis(x, fs, float(lo), float(lo + bw))
                if k is not None:
                    rows.append({"low_hz": round(float(lo), 1), "high_hz": round(float(lo + bw), 1), "kurtosis": round(k, 3)})
        rows.sort(key=lambda r: -r["kurtosis"])
        impulsive = [r for r in rows if r["kurtosis"] >= _IMPULSIVE_K]
        max_row = rows[0] if rows else None
        max_k = float(max_row["kurtosis"]) if max_row else None

        observed: dict[str, object] = {
            "max_band_kurtosis": max_k,
            "max_band": [max_row["low_hz"], max_row["high_hz"]] if max_row else None,
            "impulsive_threshold": _IMPULSIVE_K,
            "quiet_threshold": _QUIET_K,
            "impulsive_bands": impulsive[:8],
            "top_bands": rows[:8],
            "scan_seconds": round(n_scan / fs, 1),
            "bandwidths_hz": list(_BANDWIDTHS_HZ),
            "scan_floor_hz": _MIN_LOW_HZ,
        }

        supports: list[EvidenceSupport] = []
        refutes: list[EvidenceSupport] = []
        quality_flags: list[str] = []
        if max_k is not None and impulsive:
            quality_flags.append("impulsive_bands_present")
        elif max_k is not None and max_k <= _QUIET_K:
            # 全频段无冲击 —— 带内级低冲击基线, 弱反证局部故障 (mapper 再 ×0.5 对称弱化)。
            quality_flags.append("band_impulsiveness_quiet")
            refutes = [
                EvidenceSupport(hypothesis=name, support_strength=strength)
                for name, strength in _FAULT_REFUTE_STRENGTH.items()
            ]
        else:
            quality_flags.append("band_impulsiveness_intermediate")

        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Audit band impulsiveness / demodulation coverage")),
            observed,
        )
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="band_impulsiveness_assessment",
            method=self.action_card.name,
            confidence_hint=0.7 if max_k is not None else 0.3,
            observed=observed,
            supports=supports,
            refutes=refutes,
            does_not_prove=_DOES_NOT_PROVE,
            limitations=[
                "带通峭度对孤立离群点敏感；冲击带须经 envelope_spectrum 解调验证特征线。",
                "扫描下限 200 Hz，调制线区（fc/f_srel 低次谐波）不在审计范围。",
            ],
            assumptions=[f"前 {int(_SCAN_SECONDS)} s、第 0 通道；Butterworth 4 阶带通。"],
            quality_flags=quality_flags,
            recommended_next_questions=(
                [
                    f"冲击带 {impulsive[0]['low_hz']:.0f}-{impulsive[0]['high_hz']:.0f} Hz 是否已被 envelope_spectrum 解调并对照特征线？"
                ]
                if impulsive
                else []
            ),
        )
        return finalize_skill_result({"band_impulsiveness": observed}, analysis, None, [], [evidence])
