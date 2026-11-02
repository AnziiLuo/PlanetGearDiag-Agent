from __future__ import annotations

from typing import Any

from core.config import get_peak_detection_default
from schemas.parameter_schema import ParameterSource

from parameterization.band_parameter_builder import BandParameterBuilder
from parameterization.order_parameter_builder import OrderParameterBuilder
from parameterization.segment_selector import SegmentSelector
from parameterization.spectral_parameter_builder import SpectralParameterBuilder
from parameterization.tsa_parameter_builder import TsaParameterBuilder


_SPECTRAL_SKILLS = {"welch_psd", "gmf_sideband_detector", "peak_to_theory_matcher", "cepstrum_analysis"}
_ENVELOPE_SKILLS = {"envelope_spectrum"}
_ORDER_SKILLS = {"order_spectrum", "order_envelope_spectrum", "angular_resampler"}
_TSA_SKILLS = {"shaft_tsa", "gearmesh_tsa", "tsa_residual"}


class ParameterResolver:
    def __init__(
        self,
        segment_selector: SegmentSelector | None = None,
        spectral_builder: SpectralParameterBuilder | None = None,
        band_builder: BandParameterBuilder | None = None,
        order_builder: OrderParameterBuilder | None = None,
        tsa_builder: TsaParameterBuilder | None = None,
    ) -> None:
        self.segment_selector = segment_selector or SegmentSelector()
        self.spectral_builder = spectral_builder or SpectralParameterBuilder()
        self.band_builder = band_builder or BandParameterBuilder()
        self.order_builder = order_builder or OrderParameterBuilder()
        self.tsa_builder = tsa_builder or TsaParameterBuilder()

    def resolve(
        self,
        skill_name: str,
        context: dict[str, object],
        user_overrides: dict[str, object] | None = None,
    ) -> tuple[dict[str, Any], list[ParameterSource]]:
        user_overrides = user_overrides or {}
        parameters: dict[str, Any] = {}
        sources: list[ParameterSource] = []

        seg = self.segment_selector.select(
            session_id=str(context.get("session_id", "")),
            signal_id=str(context.get("signal_id", "")),
            skill_name=skill_name,
            question_type=str(context.get("question_type") or ""),
            user_segment_id=user_overrides.get("segment_id"),
            usable_segments=context.get("usable_segments"),  # type: ignore[arg-type]
        )
        if seg.segment_id:
            parameters["segment_id"] = seg.segment_id
            sources.append(ParameterSource(name="segment_id", value=seg.segment_id, source=seg.source if seg.source in {"user", "default", "agent", "theoretical_reference", "quality_state", "usable_segment", "previous_tool_result", "skill_action_card"} else "default", reason=seg.reason))
        if seg.secondary_segment_ids:
            parameters["secondary_segment_ids"] = seg.secondary_segment_ids

        if skill_name in _SPECTRAL_SKILLS:
            spec = self.spectral_builder.build(context, skill_name, user_overrides)
            resolution_meta = self._build_resolution_metadata(context, skill_name, spec.nperseg)
            parameters.update({
                "nperseg": spec.nperseg,
                "overlap": spec.overlap,
                "window": spec.window,
                "max_freq_hz": spec.max_freq_hz,
                "tolerance_percent": spec.tolerance_percent,
                **resolution_meta,
            })
            # B3: speed_refiner 写回的 δ 作为参照生成初值 (skill 内两遍精修仍可再修残差)。
            refined_scale = context.get("refined_speed_scale")
            if isinstance(refined_scale, (int, float)) and refined_scale > 0:
                parameters["refined_speed_scale"] = float(refined_scale)
            if skill_name == "peak_to_theory_matcher":
                match_cfg = get_peak_detection_default("peak_to_theory_match")
                for name, default in {
                    "sideband_aware_matching": match_cfg.get("sideband_aware_matching", True),
                    "sideband_guard_ratio": match_cfg.get("sideband_guard_ratio", 0.45),
                    "base_center_tolerance_percent": match_cfg.get("base_center_tolerance_percent", 0.5),
                    "max_sideband_order_for_reference_labels": match_cfg.get("max_sideband_order_for_reference_labels", 3),
                }.items():
                    parameters[name] = user_overrides.get(name, default)
            for name, src in spec.sources.items():
                sources.append(ParameterSource(name=name, value=parameters.get(name), source=self._cast_source(src), reason=f"Spectral builder source={src}."))
            if skill_name == "peak_to_theory_matcher":
                for name in (
                    "sideband_aware_matching",
                    "sideband_guard_ratio",
                    "base_center_tolerance_percent",
                    "max_sideband_order_for_reference_labels",
                ):
                    sources.append(
                        ParameterSource(
                            name=name,
                            value=parameters.get(name),
                            source="user" if name in user_overrides else "agent",
                            reason="Sideband-aware peak-to-theory matching policy.",
                        )
                    )
            for name in (
                "frequency_resolution_hz",
                "target_frequency_resolution_hz",
                "frequency_resolution_quality",
            ):
                sources.append(ParameterSource(name=name, value=parameters.get(name), source="agent", reason="Derived from sampling_rate_hz, nperseg and theoretical sideband spacing."))

        if skill_name in _ENVELOPE_SKILLS:
            band = self.band_builder.build(context, skill_name, user_overrides)
            parameters["low_hz"] = band.low_hz
            parameters["high_hz"] = band.high_hz
            parameters["band_source"] = band.source
            parameters["band_confidence"] = band.confidence
            parameters["requires_human_confirmation"] = band.requires_human
            # B3: 包络峰匹配同样以精修 δ 为参照初值。
            refined_scale = context.get("refined_speed_scale")
            if isinstance(refined_scale, (int, float)) and refined_scale > 0:
                parameters["refined_speed_scale"] = float(refined_scale)
            # C1: 退化带标记透传 (envelope observed → mapper ×0.4 降权; 不进 B1 锚定集)。
            if band.band_role:
                parameters["band_role"] = band.band_role
            sources.append(ParameterSource(
                name="band",
                value={"low_hz": band.low_hz, "high_hz": band.high_hz},
                source=self._cast_source(band.source),
                reason=band.reason,
            ))

        if skill_name in _ORDER_SKILLS:
            order = self.order_builder.build(context, skill_name, user_overrides)
            parameters.update({
                "samples_per_revolution": order.samples_per_revolution,
                "order_max": order.order_max,
                "reference_member": order.reference_member,
            })
            for name, src in order.sources.items():
                sources.append(ParameterSource(
                    name=name,
                    value=parameters.get(name),
                    source=self._cast_source(src),
                    reason=f"Order builder source={src}.",
                ))

        if skill_name in _TSA_SKILLS:
            tsa = self.tsa_builder.build(context, skill_name, user_overrides)
            parameters.update({
                "samples_per_cycle": tsa.samples_per_cycle,
                "cycle_count": tsa.cycle_count,
                "reference_member": tsa.reference_member,
            })
            for name, src in tsa.sources.items():
                sources.append(ParameterSource(
                    name=name,
                    value=parameters.get(name),
                    source=self._cast_source(src),
                    reason=f"TSA builder source={src}.",
                ))

        return parameters, sources

    @staticmethod
    def _build_resolution_metadata(context: dict[str, object], skill_name: str, nperseg: int) -> dict[str, Any]:
        fs = float(context.get("sampling_rate_hz") or 0.0)
        min_spacing_raw = context.get("min_sideband_spacing_hz")
        min_spacing = float(min_spacing_raw) if isinstance(min_spacing_raw, (int, float)) and min_spacing_raw > 0 else None
        gap_raw = context.get("min_reference_gap_hz")
        min_gap = float(gap_raw) if isinstance(gap_raw, (int, float)) and gap_raw > 0 else None
        resolution = fs / nperseg if fs > 0 and nperseg > 0 else None
        # C2 (PoC改进建议): matcher/gmf 的判别基准改用全参照集最小相邻间距
        # (min_reference_gap_hz), 而非最小间距候选 —— (fs−fc) vs 2fp 差 0.84Hz
        # 这类判别按 carrier(2.4Hz)/8 会误判 good。缺 gap 时回落 spacing 旧语义。
        discriminating = skill_name in {"gmf_sideband_detector", "peak_to_theory_matcher"}
        basis = (min_gap if discriminating and min_gap else min_spacing)
        divisor = 8.0 if discriminating else 3.0
        target = basis / divisor if basis else None
        ratio = resolution / basis if resolution is not None and basis else None
        warnings: list[str] = []
        if ratio is None:
            quality = "unknown"
        elif ratio <= 1.0 / 8.0:
            quality = "good"
        elif ratio <= 1.0 / 5.0:
            quality = "acceptable"
        elif ratio <= 1.0 / 3.0:
            quality = "coarse"
        else:
            quality = "insufficient"
        if discriminating and quality in {"coarse", "insufficient"} and resolution is not None and basis:
            warnings.append(
                f"frequency resolution {resolution:.3f} Hz is coarse for minimum reference gap {basis:.3f} Hz"
            )
        return {
            "frequency_resolution_hz": resolution,
            "target_frequency_resolution_hz": target,
            "min_sideband_spacing_hz": min_spacing,
            "min_reference_gap_hz": min_gap,
            "resolution_ratio_to_min_spacing": ratio,
            "frequency_resolution_quality": quality,
            "parameter_warnings": warnings,
        }

    @staticmethod
    def _cast_source(raw: str) -> str:
        allowed = {"user", "default", "agent", "theoretical_reference", "quality_state", "usable_segment", "previous_tool_result", "skill_action_card", "spectral_kurtosis", "fast_kurtogram"}
        if raw in allowed:
            return raw if raw in {"user", "default", "agent", "theoretical_reference", "quality_state", "usable_segment", "previous_tool_result", "skill_action_card"} else "previous_tool_result"
        return "default"
