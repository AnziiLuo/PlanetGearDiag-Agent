from __future__ import annotations

from parameterization.spectral_parameter_builder import SpectralParameterBuilder


def resolve_direct_welch_nperseg(parameters: dict[str, object], sample_count: int) -> tuple[int, str]:
    """Resolve a stable direct-skill Welch nperseg and its source.

    ParameterAgent already handles theory-aware resolution. Direct skill calls
    lack that context, so they use the same stable fallback as
    SpectralParameterBuilder instead of a signal-length-dependent len//4 value.

    I5 (PoC改进建议): 直调路径若带 ``min_sideband_spacing_hz`` + ``sampling_rate_hz``
    (ParameterResolver 元数据或调用方显式给), 按 spacing/8 目标分辨率推断 nperseg ——
    默认 1024 在 20kHz 下是 19.5Hz 分辨率, 对行星边带 (fc≈2-5Hz) 无意义。
    """
    if "nperseg" in parameters:
        source = "user"
        raw = parameters.get("nperseg")
    else:
        spacing = parameters.get("min_sideband_spacing_hz")
        fs = parameters.get("sampling_rate_hz")
        try:
            spacing_f = float(spacing) if spacing else 0.0
            fs_f = float(fs) if fs else 0.0
        except (TypeError, ValueError):
            spacing_f = fs_f = 0.0
        if spacing_f > 0 and fs_f > 0:
            target_resolution = spacing_f / 8.0
            inferred = int(round(fs_f / max(target_resolution, 1e-3)))
            return max(1, min(max(inferred, 1024), 2 ** 18, sample_count if sample_count > 0 else inferred)), "inferred_from_min_sideband_spacing"
        source = "spectral_parameter_builder.default"
        raw = SpectralParameterBuilder.DEFAULT_NPERSEG
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = SpectralParameterBuilder.DEFAULT_NPERSEG
        source = "spectral_parameter_builder.default"
    if sample_count <= 0:
        return max(1, value), source
    return max(1, min(value, sample_count)), source
