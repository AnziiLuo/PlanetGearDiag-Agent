from __future__ import annotations

from schemas.parameter_schema import ParameterValidationIssue


_ENVELOPE_SKILLS = {"envelope_spectrum"}
_ORDER_SKILLS = {"order_spectrum", "order_envelope_spectrum", "angular_resampler"}


class ParameterValidator:
    def validate(
        self,
        skill_name: str,
        parameters: dict[str, object],
        context: dict[str, object],
    ) -> list[ParameterValidationIssue]:
        issues: list[ParameterValidationIssue] = []
        fs = float(context.get("sampling_rate_hz") or 0.0)
        nyquist = fs / 2.0 if fs > 0 else 0.0

        if skill_name in _ENVELOPE_SKILLS:
            low = parameters.get("low_hz")
            high = parameters.get("high_hz")
            if low is None or high is None:
                issues.append(ParameterValidationIssue(
                    field="band",
                    severity="high",
                    message=f"{skill_name} requires both low_hz and high_hz.",
                ))
            else:
                low_f = float(low)
                high_f = float(high)
                if low_f <= 0:
                    issues.append(ParameterValidationIssue(
                        field="band.low_hz",
                        severity="high",
                        message="Band low_hz must be strictly positive.",
                    ))
                if nyquist > 0 and high_f >= nyquist:
                    issues.append(ParameterValidationIssue(
                        field="band.high_hz",
                        severity="high",
                        message="Band high_hz must be below Nyquist frequency.",
                    ))
                if low_f >= high_f:
                    issues.append(ParameterValidationIssue(
                        field="band",
                        severity="high",
                        message="Band low_hz must be less than high_hz.",
                    ))

        if skill_name in _ORDER_SKILLS:
            phase_available = bool((context.get("quality_state") or {}).get("phase_curve_available", False))
            if not phase_available:
                issues.append(ParameterValidationIssue(
                    field="phase_curve",
                    severity="high",
                    message="Order analysis requires tachometer or phase curve evidence.",
                ))
            spr = parameters.get("samples_per_revolution")
            order_max = parameters.get("order_max")
            if isinstance(spr, (int, float)) and isinstance(order_max, (int, float)) and order_max > spr / 2.0:
                issues.append(ParameterValidationIssue(
                    field="order_max",
                    severity="medium",
                    message="order_max should not exceed samples_per_revolution / 2.",
                ))

        nperseg = parameters.get("nperseg")
        if isinstance(nperseg, int) and nperseg < 64:
            issues.append(ParameterValidationIssue(
                field="nperseg",
                severity="medium",
                message="nperseg below 64 yields poor frequency resolution.",
            ))
        if skill_name in {"gmf_sideband_detector", "peak_to_theory_matcher"}:
            quality = str(parameters.get("frequency_resolution_quality") or "unknown")
            if quality in {"coarse", "insufficient"}:
                issues.append(ParameterValidationIssue(
                    field="nperseg",
                    severity="medium",
                    message=(
                        "frequency resolution is coarse for the minimum sideband spacing; "
                        "sideband count and symmetry should be treated as candidate evidence."
                    ),
                ))
            elif quality == "unknown" and isinstance(nperseg, int):
                min_spacing = parameters.get("min_sideband_spacing_hz")
                if isinstance(min_spacing, (int, float)) and min_spacing > 0 and fs > 0:
                    resolution = fs / max(nperseg, 1)
                    if resolution > float(min_spacing) / 5.0:
                        issues.append(ParameterValidationIssue(
                            field="nperseg",
                            severity="medium",
                            message=(
                                "frequency resolution is coarse for the minimum sideband spacing; "
                                "sideband evidence should be downgraded."
                            ),
                        ))

        max_freq = parameters.get("max_freq_hz")
        if isinstance(max_freq, (int, float)) and nyquist > 0 and max_freq > nyquist:
            issues.append(ParameterValidationIssue(
                field="max_freq_hz",
                severity="high",
                message="max_freq_hz must not exceed Nyquist frequency.",
            ))

        if parameters.get("requires_human_confirmation"):
            issues.append(ParameterValidationIssue(
                field="band",
                severity="medium",
                message="Band relies on default fallback; ambiguous parameter requires human confirmation.",
            ))

        return issues
