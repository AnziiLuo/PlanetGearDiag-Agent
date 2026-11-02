"""``cepstrum_analysis``：倒频谱分析。

立场：
- 倒频谱把\"等间距边带族\"压缩成单峰，专门用于 *边带间距估计*；
- 用于回答 ``estimate_sideband_interval``；
- 输出 quefrency 域峰，``observed[\"top_quefrency_sec\"]`` 转 1/f 即得到边带间距；
- ``does_not_prove`` 必含 ``specific_fault_component`` —— 倒频谱只给\"间距\"不给\"故障件\"；
- limitations：倒频谱对 broadband noise 极敏感，需先 PSD 排除噪声主导。
"""

from __future__ import annotations

from dsp.cepstrum import real_cepstrum
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, build_peak_table, build_plot_artifact, finalize_skill_result, load_selected_signal
from dsp.peaks import detect_peaks


class CepstrumAnalysisSkill(BaseSkill):
    action_card = SkillActionCard(
        name="cepstrum_analysis",
        description="Compute real cepstrum for spacing analysis.",
        diagnostic_intents=["inspect_cepstral_spacing"],
        evidence_targets=["cepstral_sideband_spacing"],
        required_inputs=["signal_selection"],
        outputs=["cepstrum"],
        does_not_prove=["fault_location"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        cep = real_cepstrum(data, signal.sampling_rate_hz)
        all_peaks = detect_peaks(cep.x_values, cep.y_values, self.action_card.name, float(parameters.get("min_prominence", 0.0)))
        # 倒频关注窗 (有 reference 时): 参照间距 ∈ [min_spacing, max_spacing] →
        # 有效倒频 ∈ [0.5/max_spacing, 1.5/min_spacing]。低于窗左界的区域是谱包络
        # 大幅值区 (非边带间距信息), 不裁掉会把有效峰在图上压成近零平线, 也会污染峰表。
        # 保护: <1Hz 的低频参照不参与定窗 (实测会把窗右界拉到秒级); 右界再 cap 0.8s
        # (覆盖 fc≈1.9Hz/470rpm 以上的常见工况)。
        candidates = self._reference_spacings(context)
        spacing_values = [v for _, v in candidates if v >= 1.0]
        focus_lo: float | None = None
        focus_hi: float | None = None
        if spacing_values:
            focus_lo = 0.5 / max(spacing_values)
            focus_hi = min(1.5 / min(spacing_values), 0.8)
        default_min_q = focus_lo if focus_lo is not None else 0.002  # 无 reference: 跳过 <2ms 包络区
        min_quefrency_sec = float(parameters.get("min_quefrency_sec", default_min_q))
        default_max_q = min(0.2, signal.duration_sec / 4.0)
        if focus_hi is not None:
            default_max_q = min(max(default_max_q, focus_hi), signal.duration_sec / 4.0)
        max_quefrency_sec = float(parameters.get("max_quefrency_sec", default_max_q))
        peaks = [
            peak
            for peak in all_peaks
            if min_quefrency_sec <= peak.x_value <= max_quefrency_sec
        ]
        # P1-1 (故障诊断分析优化.md): 把 1/quefrency 对照理论边带候选, 让 mapper 能按
        # 成员唯一线归属倒谱间距 —— 旧静态路由给 sun/ring/planet 无差别 0.65。
        matched_spacings = self._match_spacings(candidates, peaks)
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Compute cepstrum")),
            {
                "peak_count": len(peaks),
                "min_quefrency_sec": min_quefrency_sec,
                "max_quefrency_sec": max_quefrency_sec,
                "focus_window_source": "theoretical_reference" if spacing_values else "default",
            },
        )
        peak_table = build_peak_table(analysis, "sec", peaks)
        # 绘图范围与峰筛选窗一致: 右界裁掉数十秒的空尾, 左界裁掉谱包络大幅值区
        # (2400rpm 实测: 不裁左界时数据全部压在坐标最左侧, 其余近零)。
        artifact = build_plot_artifact(
            analysis, "cepstrum", cep.x_values, cep.y_values, "sec", "cepstrum", "Real Cepstrum",
            x_max=max_quefrency_sec * 1.2,
            x_min=min_quefrency_sec * 0.8,
        )
        evidence = build_evidence(
            context,
            "cepstral_sideband_spacing",
            self.action_card.name,
            {
                "top_peaks": [peak.model_dump() for peak in peaks[:10]],
                "matched_spacings": matched_spacings,
            },
            "cepstral_repetition_observed",
            0.65,
            self.action_card.does_not_prove,
            ["Cepstral peaks indicate periodic spacing but do not localize a component."],
            ["Should the strongest quefrency be compared against carrier or planet-pass spacing?"],
        )
        return finalize_skill_result({"cepstrum": cep.model_dump(mode="json")}, analysis, peak_table, [artifact], [evidence])

    @staticmethod
    def _reference_spacings(context: SkillExecutionContext) -> list[tuple[str, float]]:
        """theoretical reference 边带候选 (name, value_hz); 无 reference 时空表。"""
        repo = context.repositories.get("theoretical_reference_repository")
        if repo is None:
            return []
        try:
            reference = repo.get_by_session(context.session_id)
        except Exception:  # noqa: BLE001 — reference 缺失不应让倒谱失败
            return []
        if reference is None:
            return []
        return [
            (str(c.name), float(c.value_hz))
            for c in (reference.sideband_candidates or [])
            if getattr(c, "value_hz", None)
        ]

    @staticmethod
    def _match_spacings(candidates: list[tuple[str, float]], peaks, tolerance_rel: float = 0.02) -> list[dict[str, object]]:
        """1/quefrency 对照 reference 边带候选 (±2%); 无候选时返回空表。"""
        if not candidates:
            return []
        matched: list[dict[str, object]] = []
        for peak in peaks[:10]:
            q = float(peak.x_value)
            if q <= 0:
                continue
            spacing_hz = 1.0 / q
            for name, value in candidates:
                if value <= 0:
                    continue
                rel_err = abs(spacing_hz - value) / value
                if rel_err <= tolerance_rel:
                    matched.append(
                        {
                            "quefrency_sec": round(q, 6),
                            "spacing_hz": round(spacing_hz, 4),
                            "reference": name,
                            "reference_hz": round(value, 4),
                            "relative_error": round(rel_err, 5),
                            "amplitude": float(getattr(peak, "amplitude", 0.0) or 0.0),
                        }
                    )
        return matched
