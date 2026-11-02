"""skill ``speed_reference_validator``：转速参照核验（P0-4，故障诊断分析优化.md）。

定位（deterministic 前置）
---------------------------
本 skill 是 **deterministic 前置**，由 ``start_session_atomic`` 自动触发，
**不在 LLM controller 的 tool 列表里**。

为什么需要它
------------
S1 事故（DS_20260713023832）：signal metadata 标称 1100 rpm、实际 1200.7 rpm
（偏差 9%），整个理论参照系错位 —— 实测 1×GMF 强峰被错误解释为
``GMF+3×f_snc``，产出"几何偏差"误报。``speed_refiner`` 的 ±2% 窗口无法
纠正这种量级的元数据错误。

行为
----
对 l=1..7×GMF **谐波族** 做 ±10% 尺度网格搜索（单峰可有多解，7 条谐波同时
错位无法自圆），比较最优尺度 δ 与标称：

- |δ−1| ≤ 2%      → consistent：supports ``speed_reference_consistent``（交给
  ``speed_refiner`` 精修）；
- 2% < |δ−1| ≤ 10% → mismatch：强支持 ``tach_or_speed_reference_error``（0.7），
  quality flag ``speed_reference_mismatch`` + blackboard warning（由
  start_session 落）。finalize 一致性闸（P1-2）读取该 flag 后阻止成员级定位结论。
- 网格无显著峰     → unresolved：quality flag ``speed_reference_unresolved``。

容错
----
任何读信号 / 解运动学失败都降级为 skip（不产 evidence、不抛错）——
否则 ``start_session_atomic`` 外层 except 会回滚整个 session。
"""

from __future__ import annotations

import numpy as np

from core.ids import new_evidence_id
from data.preprocessing.signal_reader import SignalReader
from dsp.planetary import calculate_mesh_frequency, solve_simple_planetary
from dsp.spectral import welch_psd
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.gear_schema import GearConfigModel
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.planetary_kinematics.nominal_speed_resolver import resolve_nominal_speed_with_source
from skills.skill_result import SkillResult

_SEARCH_REL = 0.10      # ±10% 全局搜索窗（覆盖 S1 的 9% 元数据错误）
_GRID_STEP = 2e-4       # δ 网格步长
_CONSISTENT_REL = 0.02  # ≤2% 视为一致（交给 speed_refiner 精修）
_MIN_MARGIN = 0.5       # 最优 δ 的平均 log10 功率须超过网格中位数 0.5（≈3× 功率）
_MAX_HARMONIC = 7
_NPERSEG = 2 ** 18

_DOES_NOT_PROVE = ["gear_fault", "fault_location", "fault_severity"]
_LIMITATIONS = [
    "谐波族拟合假设齿数配置正确；齿数错误会表现为 unresolved 或系统性 δ 偏移。",
    "±10% 窗口外的转速错误（如单位错写）由 unit_converter / metadata_validator 拦截。",
]


def _grid_scores(freqs: np.ndarray, amps: np.ndarray, gmf: float, deltas: np.ndarray) -> np.ndarray:
    """对每个尺度 δ 计算 l×GMF×δ (l=1..7) 处局部峰的平均 log10 功率。"""
    bin_hz = float(freqs[1] - freqs[0]) if freqs.size > 1 else 1.0
    nyq = float(freqs[-1])
    scores = np.full(len(deltas), -np.inf)
    for i, d in enumerate(deltas):
        s, n = 0.0, 0
        for l in range(1, _MAX_HARMONIC + 1):
            center = l * gmf * d
            if center >= nyq - 2 * bin_hz:
                break
            half = max(2.0 * bin_hz, 3e-4 * center)
            i0, i1 = np.searchsorted(freqs, [center - half, center + half])
            if i1 <= i0:
                continue
            s += float(np.log10(float(np.max(amps[i0:i1])) + 1e-30))
            n += 1
        if n >= 2:
            scores[i] = s / n
    return scores


class SpeedReferenceValidatorSkill(BaseSkill):
    action_card = SkillActionCard(
        name="speed_reference_validator",
        description=(
            "Validate the nominal speed metadata against the measured GMF harmonic "
            "family via a +/-10% scale grid search; large mismatches activate "
            "tach_or_speed_reference_error before any theoretical reference is built."
        ),
        diagnostic_intents=["validate_speed_reference"],
        evidence_targets=["speed_reference_check"],
        required_inputs=[],
        outputs=["speed_reference_check"],
        does_not_prove=_DOES_NOT_PROVE,
        recommended_followups=[],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        try:
            return self._run_checked(context, parameters)
        except Exception as exc:  # noqa: BLE001 — 前置不能抛错，否则整个 session 被回滚
            return SkillResult(
                output={"speed_reference_check": {"skipped": True, "reason": str(exc)}, "warnings": []},
                evidences=[],
            )

    def _run_checked(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        asset = context.repositories["asset_repository"].get(context.asset_id)
        if asset is None or asset.gear_config is None:
            return SkillResult(
                output={"speed_reference_check": {"skipped": True, "reason": "no gear config"}, "warnings": []},
                evidences=[],
            )
        resolved = resolve_nominal_speed_with_source(context, parameters)
        if resolved.nominal_speed is None:
            # 无标称转速：operating_condition_parser 已发弱反证，这里直接跳过。
            return SkillResult(
                output={"speed_reference_check": {"skipped": True, "reason": "no nominal speed"}, "warnings": []},
                evidences=[],
            )

        cfg = asset.gear_config
        if not isinstance(cfg, GearConfigModel):
            cfg = GearConfigModel.model_validate(cfg)
        cfg = cfg.model_copy(deep=True)
        cfg.nominal_speed = resolved.nominal_speed
        speed_map = solve_simple_planetary(cfg)
        gmf = float(calculate_mesh_frequency(cfg, speed_map)["value_hz"])
        if gmf <= 0:
            return SkillResult(
                output={"speed_reference_check": {"skipped": True, "reason": "gmf<=0"}, "warnings": []},
                evidences=[],
            )

        if not context.signal_ids:
            raise ValueError("no signal_ids associated with this session")
        signal = context.repositories["signal_repository"].get(context.signal_ids[0])
        if signal is None:
            raise ValueError(f"signal not found: {context.signal_ids[0]}")
        data = np.asarray(
            SignalReader(context.repositories["object_store"]).read(signal.file_uri), dtype=float
        )
        channel0 = data[:, 0] if data.ndim > 1 else data
        fs = float(signal.sampling_rate_hz)
        spectrum = welch_psd(channel0, fs, nperseg=min(len(channel0), _NPERSEG), overlap=0.5, max_freq_hz=None)
        freqs = np.asarray(spectrum.x_values, dtype=float)
        amps = np.asarray(spectrum.y_values, dtype=float)

        deltas = np.arange(1.0 - _SEARCH_REL, 1.0 + _SEARCH_REL + 1e-9, _GRID_STEP)
        scores = _grid_scores(freqs, amps, gmf, deltas)
        finite = np.isfinite(scores)
        warnings: list[str] = []
        if not np.any(finite):
            verdict, delta_best, margin = "unresolved", None, None
        else:
            best_i = int(np.nanargmax(np.where(finite, scores, -np.inf)))
            delta_best = float(deltas[best_i])
            margin = float(scores[best_i] - np.median(scores[finite]))
            if margin < _MIN_MARGIN:
                verdict, delta_best = "unresolved", None
            elif abs(delta_best - 1.0) <= _CONSISTENT_REL:
                verdict = "consistent"
            else:
                verdict = "mismatch"

        observed: dict[str, object] = {
            "verdict": verdict,
            "nominal_gmf_hz": round(gmf, 4),
            "best_scale": round(delta_best, 6) if delta_best is not None else None,
            "deviation_percent": round((delta_best - 1.0) * 100.0, 3) if delta_best is not None else None,
            "grid_margin_log10": round(margin, 3) if margin is not None else None,
            "search_window_percent": _SEARCH_REL * 100.0,
            "nominal_speed": {
                "member": resolved.nominal_speed.member,
                "value": resolved.nominal_speed.value,
                "unit": resolved.nominal_speed.unit,
            },
        }

        supports: list[EvidenceSupport] = []
        quality_flags: list[str] = []
        confidence = 0.6
        next_questions: list[str] = []
        if verdict == "consistent":
            supports = [EvidenceSupport(hypothesis="speed_reference_consistent", support_strength=0.5)]
            quality_flags = ["speed_reference_consistent"]
            confidence = 0.7
        elif verdict == "mismatch":
            supports = [EvidenceSupport(hypothesis="tach_or_speed_reference_error", support_strength=0.7)]
            quality_flags = ["speed_reference_mismatch"]
            confidence = 0.85
            measured = resolved.nominal_speed.value * delta_best
            observed["suggested_speed"] = {
                "member": resolved.nominal_speed.member,
                "value": round(measured, 2),
                "unit": resolved.nominal_speed.unit,
            }
            warnings.append(
                f"speed_reference_mismatch: nominal {resolved.nominal_speed.value} "
                f"{resolved.nominal_speed.unit} vs measured GMF-family fit "
                f"{measured:.1f} {resolved.nominal_speed.unit} "
                f"(deviation {abs(delta_best - 1.0) * 100:.1f}%); all theoretical "
                "references built from the nominal speed are unreliable until resolved."
            )
            next_questions = [
                "标称转速与实测谐波族偏差过大：确认转速来源（tach/铭牌/工况记录），或用 suggested_speed 重建 asset/signal 元数据。"
            ]
        else:
            quality_flags = ["speed_reference_unresolved"]
            confidence = 0.3
            next_questions = [
                "GMF 谐波族在 ±10% 窗内无显著峰：确认齿数配置与传感器通道，或该信号啮合线能量过弱。"
            ]

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="speed_reference_check",
            method=self.action_card.name,
            confidence_hint=confidence,
            observed=observed,
            supports=supports,
            refutes=[],
            does_not_prove=_DOES_NOT_PROVE,
            limitations=_LIMITATIONS,
            assumptions=["齿数配置正确；谐波族拟合使用信号第 0 通道全长 Welch PSD。"],
            quality_flags=quality_flags,
            recommended_next_questions=next_questions,
        )
        return SkillResult(
            output={"speed_reference_check": observed, "warnings": warnings},
            evidences=[evidence],
        )
