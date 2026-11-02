from __future__ import annotations

from dataclasses import dataclass


_BAND_PRIORITY = (
    "user",
    "spectral_kurtosis",
    "fast_kurtogram",
    "previous_tool_result",
    "default",
)


@dataclass
class BandResult:
    low_hz: float | None
    high_hz: float | None
    source: str
    reason: str
    confidence: float
    requires_human: bool
    band_role: str | None = None


def _max_candidate_hz(context: dict[str, object]) -> float | None:
    """C1: 从 theoretical_reference_summary 取最大 LFCF/候选间距 (带宽充分性基准)。"""
    ref = context.get("theoretical_reference_summary")
    if not isinstance(ref, dict):
        return None
    values: list[float] = []
    for cand in ref.get("sideband_candidates") or []:
        try:
            v = float(cand.get("value_hz") if isinstance(cand, dict) else getattr(cand, "value_hz", 0.0))
        except (TypeError, ValueError):
            continue
        if v > 0:
            values.append(v)
    return max(values) if values else None


def _finalize_band(result: BandResult, context: dict[str, object]) -> BandResult:
    """C1 (PoC改进建议): 带宽 < 2×max(LFCF 候选) 的解调带是退化带。

    高于半带宽的调制结构性不可见 —— 旧 PoC 用 9.77Hz 宽的 kurtogram 带回答
    "60.57Hz 太阳轮特征是否存在", 得到方法学假阴性。标
    ``band_role=degenerate_low_frequency``: 不进 B1 锚定集, mapper 支持 ×0.4,
    且不得作为"特征缺席"的反证来源。
    """
    max_lfcf = _max_candidate_hz(context)
    if (
        max_lfcf
        and result.low_hz is not None
        and result.high_hz is not None
        and (result.high_hz - result.low_hz) < 2.0 * max_lfcf
    ):
        result.band_role = "degenerate_low_frequency"
        result.reason = (
            f"{result.reason} [C1: bandwidth {result.high_hz - result.low_hz:.1f}Hz < 2x max LFCF "
            f"{max_lfcf:.1f}Hz - modulation above half-bandwidth is structurally invisible]"
        )
    return result


class BandParameterBuilder:
    """Resolve envelope_spectrum band per plan §10.3 priority chain."""

    def build(
        self,
        context: dict[str, object],
        skill_name: str,
        user_overrides: dict[str, object] | None = None,
    ) -> BandResult:
        return _finalize_band(self._resolve(context, skill_name, user_overrides), context)

    def _resolve(
        self,
        context: dict[str, object],
        skill_name: str,
        user_overrides: dict[str, object] | None = None,
    ) -> BandResult:
        user_overrides = user_overrides or {}
        if "band" in user_overrides:
            band = user_overrides["band"]
            if isinstance(band, dict) and band.get("low_hz") is not None and band.get("high_hz") is not None:
                low_u, high_u = float(band["low_hz"]), float(band["high_hz"])
                # P8: 不再无条件给 user band 0.95. 与确定性推荐带 (SK / kurtogram) 对照,
                # 偏离越大置信越低并记录偏离 —— 防"LLM 自由选带且无锚定"导致同信号结论分叉.
                rec = (
                    context.get("spectral_kurtosis_recommended_band")
                    or context.get("fast_kurtogram_best_band")
                    or {}
                )
                rec_low, rec_high = rec.get("low_hz"), rec.get("high_hz")
                if rec_low is not None and rec_high is not None and float(rec_high) > float(rec_low):
                    rec_low, rec_high = float(rec_low), float(rec_high)
                    uc, rc = (low_u + high_u) / 2.0, (rec_low + rec_high) / 2.0
                    center_dev = abs(uc - rc) / max(rc, 1e-9)
                    overlap = max(0.0, min(high_u, rec_high) - max(low_u, rec_low))
                    rec_bw = rec_high - rec_low
                    overlap_ratio = overlap / rec_bw if rec_bw > 0 else 0.0
                    if center_dev <= 0.15 or overlap_ratio >= 0.5:
                        # 贴近推荐带: 视为有锚定, 高置信
                        return BandResult(low_u, high_u, "user",
                            "User band consistent with recommended (SK/kurtogram) band.",
                            0.9, False)
                    # 显著偏离推荐带且无证据理由: 降置信 + 标需人工确认 + 记录偏离
                    return BandResult(low_u, high_u, "user",
                        f"User band deviates from recommended [{rec_low:.0f},{rec_high:.0f}]Hz "
                        f"(center_dev={center_dev:.2f}, overlap={overlap_ratio:.2f}); "
                        "needs evidence-based justification.",
                        0.5, True)
                # 没有推荐带可对照: 中等置信 (不再无脑 0.95)
                return BandResult(low_u, high_u, "user",
                    "User-specified band; no recommended band to cross-check.",
                    0.7, False)

        sk = (context.get("spectral_kurtosis_recommended_band") or {})
        if sk.get("low_hz") is not None and sk.get("high_hz") is not None:
            return BandResult(
                low_hz=float(sk["low_hz"]),
                high_hz=float(sk["high_hz"]),
                source="spectral_kurtosis",
                reason="Recommended band from previous spectral_kurtosis evidence.",
                confidence=float(sk.get("confidence", 0.7)),
                requires_human=False,
            )

        kg = (context.get("fast_kurtogram_best_band") or {})
        if kg.get("low_hz") is not None and kg.get("high_hz") is not None:
            return BandResult(
                low_hz=float(kg["low_hz"]),
                high_hz=float(kg["high_hz"]),
                source="fast_kurtogram",
                reason="Best impulsive band from fast_kurtogram.",
                confidence=float(kg.get("confidence", 0.6)),
                requires_human=False,
            )

        prior = context.get("prior_resonance_peak_hz")
        fs = float(context.get("sampling_rate_hz") or 0.0)
        nyquist = fs / 2.0 if fs > 0 else 0.0
        if isinstance(prior, (int, float)) and prior > 0 and nyquist > 0:
            low = max(50.0, float(prior) * 0.7)
            high = min(nyquist * 0.95, float(prior) * 1.3)
            if low < high:
                return BandResult(
                    low_hz=low,
                    high_hz=high,
                    source="previous_tool_result",
                    reason="Inferred from previous resonance peak.",
                    confidence=0.55,
                    requires_human=False,
                )

        if nyquist > 0:
            return BandResult(
                low_hz=max(100.0, nyquist * 0.4),
                high_hz=min(nyquist * 0.9, nyquist * 0.85),
                source="default",
                reason="Unsafe default band; human confirmation required for envelope analysis.",
                confidence=0.25,
                requires_human=True,
            )

        return BandResult(
            low_hz=None,
            high_hz=None,
            source="default",
            reason="Sampling rate unavailable; cannot infer band.",
            confidence=0.0,
            requires_human=True,
        )

    @staticmethod
    def priority_chain() -> tuple[str, ...]:
        return _BAND_PRIORITY
