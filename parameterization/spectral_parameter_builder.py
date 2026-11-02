from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SpectralParameters:
    nperseg: int
    overlap: float
    window: str
    max_freq_hz: float
    tolerance_percent: float
    sources: dict[str, str]


class SpectralParameterBuilder:
    """Build FFT/Welch/GMF spectral parameters per plan §10.2."""

    DEFAULT_NPERSEG = 1024
    DEFAULT_OVERLAP = 0.5
    DEFAULT_WINDOW = "hann"
    DEFAULT_TOLERANCE = 2.0

    def build(
        self,
        context: dict[str, object],
        skill_name: str,
        user_overrides: dict[str, object] | None = None,
    ) -> SpectralParameters:
        user_overrides = user_overrides or {}
        sources: dict[str, str] = {}

        fs = float(context.get("sampling_rate_hz") or 0.0)
        nyquist = fs / 2.0 if fs > 0 else 0.0
        gmf_harmonics = context.get("gmf_harmonics_hz") or []
        max_gmf = max((float(h) for h in gmf_harmonics if h), default=0.0)

        if "max_freq_hz" in user_overrides:
            max_freq = float(user_overrides["max_freq_hz"])
            sources["max_freq_hz"] = "user"
        elif max_gmf > 0 and nyquist > 0:
            max_freq = float(min(nyquist * 0.9, max_gmf * 1.2))
            sources["max_freq_hz"] = "theoretical_reference"
        elif nyquist > 0:
            max_freq = nyquist * 0.5
            sources["max_freq_hz"] = "default"
        else:
            max_freq = 0.0
            sources["max_freq_hz"] = "default"

        if "nperseg" in user_overrides:
            nperseg = int(user_overrides["nperseg"])
            sources["nperseg"] = "user"
        else:
            nperseg = self._infer_nperseg(context, fs, skill_name)
            sources["nperseg"] = "agent"

        overlap = float(user_overrides.get("overlap", self.DEFAULT_OVERLAP))
        sources["overlap"] = "user" if "overlap" in user_overrides else "default"

        window = str(user_overrides.get("window", self.DEFAULT_WINDOW))
        sources["window"] = "user" if "window" in user_overrides else "default"

        if "tolerance_percent" in user_overrides:
            tolerance = float(user_overrides["tolerance_percent"])
            sources["tolerance_percent"] = "user"
        else:
            tolerance = self._infer_tolerance(context)
            sources["tolerance_percent"] = "agent"

        return SpectralParameters(
            nperseg=nperseg,
            overlap=overlap,
            window=window,
            max_freq_hz=max_freq,
            tolerance_percent=tolerance,
            sources=sources,
        )

    def _infer_nperseg(self, context: dict[str, object], fs: float, skill_name: str) -> int:
        min_spacing = context.get("min_sideband_spacing_hz")
        # C2 (PoC改进建议): matcher/gmf 的分辨率目标改用全参照集最小相邻间距
        # (判别 (fs−fc) vs 2fp / planet vs 3×carrier 的真实需求), 缺失时回落旧语义。
        if skill_name in {"gmf_sideband_detector", "peak_to_theory_matcher"}:
            gap = context.get("min_reference_gap_hz")
            if isinstance(gap, (int, float)) and gap > 0:
                min_spacing = gap
        segment_length = int(context.get("segment_length_samples") or 0)
        if isinstance(min_spacing, (int, float)) and min_spacing > 0 and fs > 0:
            policy = self._nperseg_policy_for_skill(skill_name)
            target_resolution = float(min_spacing) / float(policy["target_divisor"])
            required = int(round(fs / max(target_resolution, 1e-3)))
            if skill_name in {"gmf_sideband_detector", "peak_to_theory_matcher"}:
                nperseg = self._ceil_power_of_two(required)
            else:
                nperseg = required
            nperseg = max(int(policy["min_nperseg"]), min(nperseg, int(policy["max_nperseg"])))
        else:
            nperseg = self.DEFAULT_NPERSEG
        if segment_length > 0:
            if skill_name == "gmf_sideband_detector":
                nperseg = min(nperseg, max(256, segment_length // 4))
            else:
                nperseg = min(nperseg, segment_length)
            # When the underlying signal is shorter than 64 samples, do not enforce the minimum.
            return max(8, nperseg)
        return max(64, nperseg)

    @staticmethod
    def _nperseg_policy_for_skill(skill_name: str) -> dict[str, float | int]:
        if skill_name in {"gmf_sideband_detector", "peak_to_theory_matcher"}:
            return {
                "target_divisor": 8.0,
                # C2: 上限放宽到 2^18 (120s@20kHz 完全够), 65536 的 0.305Hz
                # 分辨率对 0.84Hz 家族判别只有 2.7 个 bin, 实际不够。
                "max_nperseg": 262144,
                "min_nperseg": 4096,
            }
        return {
            "target_divisor": 3.0,
            "max_nperseg": 16384,
            "min_nperseg": 256,
        }

    @staticmethod
    def _ceil_power_of_two(value: int) -> int:
        if value <= 1:
            return 1
        return 1 << (value - 1).bit_length()

    def _infer_tolerance(self, context: dict[str, object]) -> float:
        speed_var = (context.get("quality_state") or {}).get("speed_variation") or {}
        if speed_var.get("is_variable_speed"):
            return 5.0
        if speed_var.get("variation_percent", 0.0) > 1.0:
            return 3.0
        return self.DEFAULT_TOLERANCE
