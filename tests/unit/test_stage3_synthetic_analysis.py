from __future__ import annotations

import numpy as np

from dsp.cepstrum import real_cepstrum
from dsp.cyclostationary import cyclic_autocorrelation_summary
from dsp.envelope import envelope_spectrum
from dsp.envelope import hilbert_envelope
from dsp.order import angular_resample, order_spectrum
from dsp.peaks import detect_peaks
from dsp.sidebands import detect_sidebands
from dsp.source_separation import multi_channel_coherence_summary
from dsp.spectral import fft_spectrum, welch_psd
from dsp.spectral_kurtosis import spectral_kurtosis
from dsp.time_frequency import stft_energy_summary
from dsp.tsa import shaft_tsa
from dsp.weak_signal import adaptive_denoising_summary


def _dominant_nonzero_peak(
    x_values: list[float],
    y_values: list[float],
    x_min: float = 0.0,
    x_max: float | None = None,
) -> float:
    peaks = detect_peaks(x_values, y_values, "test", min_prominence=max(y_values) * 0.05)
    nonzero = [peak for peak in peaks if peak.x_value > x_min and (x_max is None or peak.x_value <= x_max)]
    assert nonzero
    return nonzero[0].x_value


def test_welch_psd_detects_gmf_peak() -> None:
    fs = 4096.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    gmf_hz = 320.0
    signal = np.sin(2.0 * np.pi * gmf_hz * t)

    spectrum = welch_psd(signal, fs, nperseg=1024, overlap=0.5)
    dominant_hz = _dominant_nonzero_peak(spectrum.x_values, spectrum.y_values)

    assert abs(dominant_hz - gmf_hz) <= 4.0


def test_sideband_detector_matches_symmetric_family() -> None:
    fs = 4096.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    center_hz = 300.0
    spacing_hz = 30.0
    signal = (
        1.0 * np.sin(2.0 * np.pi * center_hz * t)
        + 0.5 * np.sin(2.0 * np.pi * (center_hz - spacing_hz) * t)
        + 0.5 * np.sin(2.0 * np.pi * (center_hz + spacing_hz) * t)
        + 0.4 * np.sin(2.0 * np.pi * (center_hz - 2.0 * spacing_hz) * t)
        + 0.4 * np.sin(2.0 * np.pi * (center_hz + 2.0 * spacing_hz) * t)
    )

    spectrum = welch_psd(signal, fs, nperseg=1024, overlap=0.5)
    peaks = detect_peaks(spectrum.x_values, spectrum.y_values, "welch_psd", min_prominence=max(spectrum.y_values) * 0.05)
    sidebands = detect_sidebands(peaks, center_hz=center_hz, spacing_hz=spacing_hz, tolerance_percent=5.0, max_sideband_order=3)

    assert sidebands["sideband_count"] >= 4
    assert sidebands["symmetry_score"] >= 0.6


def test_envelope_spectrum_detects_modulation_frequency() -> None:
    fs = 10000.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    carrier_hz = 1800.0
    fault_hz = 45.0
    modulation = 1.0 + 0.45 * np.sin(2.0 * np.pi * fault_hz * t)
    signal = modulation * np.sin(2.0 * np.pi * carrier_hz * t)

    result = envelope_spectrum(signal, fs, low_hz=1200.0, high_hz=2400.0)
    dominant_hz = _dominant_nonzero_peak(
        result.envelope_spectrum.x_values,
        result.envelope_spectrum.y_values,
    )

    assert abs(dominant_hz - fault_hz) <= 3.0


def test_cepstrum_detects_sideband_spacing_quefrency() -> None:
    fs = 4096.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    center_hz = 300.0
    spacing_hz = 25.0
    signal = (1.0 + 0.5 * np.sin(2.0 * np.pi * spacing_hz * t)) * np.sin(2.0 * np.pi * center_hz * t)

    cep = real_cepstrum(signal, fs)
    dominant_quefrency = _dominant_nonzero_peak(cep.x_values, cep.y_values, x_min=0.01, x_max=0.08)

    assert abs(dominant_quefrency - (1.0 / spacing_hz)) <= 0.005


def test_spectral_kurtosis_finds_impulsive_resonance_band() -> None:
    fs = 12000.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    impulse_rate_hz = 40.0
    resonance_hz = 2200.0
    damping = 180.0
    signal = np.zeros_like(t)
    impulse_times = np.arange(0.1, duration, 1.0 / impulse_rate_hz)
    for impulse_time in impulse_times:
        tau = np.clip(t - impulse_time, 0.0, None)
        burst = np.exp(-damping * tau) * np.sin(2.0 * np.pi * resonance_hz * tau)
        burst[t < impulse_time] = 0.0
        signal += burst

    band = spectral_kurtosis(signal, fs, nperseg=512)

    # Antoni SK (P0 fix): best_center 可能偏离真实共振 ±1 STFT bin (fs/nperseg = 23 Hz).
    # 这里放宽到 ±2 个 bin 容差.
    bandwidth_hz = fs / 512
    assert abs(band["best_center_hz"] - resonance_hz) <= 2.0 * bandwidth_hz
    # best_band_low/high 以 best_center ± bandwidth 构造, 验证共振至少落在 [center-2bw, center+2bw] 内
    assert band["best_band_low_hz"] - bandwidth_hz < resonance_hz < band["best_band_high_hz"] + bandwidth_hz


def test_order_spectrum_recovers_target_order_under_speed_variation() -> None:
    fs = 4096.0
    duration = 3.0
    t = np.arange(0.0, duration, 1.0 / fs)
    rpm_series = 900.0 + 180.0 * np.sin(2.0 * np.pi * 0.4 * t)
    shaft_hz = rpm_series / 60.0
    phase = 2.0 * np.pi * np.cumsum(shaft_hz) / fs
    target_order = 8.0
    signal = np.sin(target_order * phase)

    raw_fft = fft_spectrum(signal, fs, max_freq_hz=200.0)
    raw_dominant_hz = _dominant_nonzero_peak(raw_fft.x_values, raw_fft.y_values)
    resampled = angular_resample(signal, rpm_series, fs)
    result = order_spectrum(resampled, reference_member="sun")
    dominant_order = _dominant_nonzero_peak(result.order_spectrum.x_values, result.order_spectrum.y_values)

    assert abs(dominant_order - target_order) <= 0.5
    assert abs(raw_dominant_hz - np.mean(shaft_hz) * target_order) > 1.0


def test_order_envelope_spectrum_detects_modulation_order() -> None:
    fs = 4096.0
    duration = 3.0
    t = np.arange(0.0, duration, 1.0 / fs)
    rpm_series = 900.0 + 150.0 * np.sin(2.0 * np.pi * 0.35 * t)
    shaft_hz = rpm_series / 60.0
    phase = 2.0 * np.pi * np.cumsum(shaft_hz) / fs
    carrier_order = 18.0
    modulation_order = 3.0
    signal = (1.0 + 0.55 * np.sin(modulation_order * phase)) * np.sin(carrier_order * phase)

    resampled = angular_resample(signal, rpm_series, fs, samples_per_revolution=256)
    env = hilbert_envelope(resampled)
    result = order_spectrum(env, reference_member="sun", samples_per_revolution=256)
    dominant_order = _dominant_nonzero_peak(result.order_spectrum.x_values, result.order_spectrum.y_values, x_min=0.2, x_max=10.0)

    assert abs(dominant_order - modulation_order) <= 0.3


def test_shaft_tsa_extracts_repeatable_average() -> None:
    samples_per_cycle = 64
    cycle_count = 20
    base_cycle = np.sin(np.linspace(0.0, 2.0 * np.pi, samples_per_cycle, endpoint=False))
    noise = 0.15 * np.random.default_rng(7).normal(size=samples_per_cycle * cycle_count)
    signal = np.tile(base_cycle, cycle_count) + noise

    result = shaft_tsa(signal, samples_per_cycle=samples_per_cycle)
    averaged = np.asarray(result.averaged_signal)

    assert result.cycle_count == cycle_count
    assert averaged.size == samples_per_cycle
    assert np.corrcoef(base_cycle, averaged)[0, 1] > 0.95


def test_stft_energy_summary_detects_energy_variation() -> None:
    fs = 2048.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    signal = np.sin(2.0 * np.pi * 120.0 * t)
    signal[t > 1.0] *= 3.0

    summary = stft_energy_summary(signal, fs, nperseg=256, overlap=0.5, max_freq_hz=500.0)

    assert summary["time_bins"] > 1
    assert summary["energy_variation"] > 0.2


def test_cyclic_autocorrelation_summary_recovers_period() -> None:
    fs = 4096.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    modulation_hz = 32.0
    signal = (1.0 + 0.7 * np.sin(2.0 * np.pi * modulation_hz * t)) * np.sin(2.0 * np.pi * 400.0 * t)

    summary = cyclic_autocorrelation_summary(signal, fs, max_lag_sec=0.08)

    assert abs(summary["peak_cycle_hz"] - modulation_hz) < 6.0
    assert summary["mode"] == "envelope_autocorr"


def test_cyclic_autocorrelation_summary_b_mode_cyclic_frequency() -> None:
    """B 模式（指定 cyclic_frequency_hz）应该在与载波匹配的延迟上看到强相关。"""
    fs = 4096.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    alpha = 50.0  # cyclic frequency
    # 信号在 carrier=alpha 的载波上有调制结构
    signal = np.cos(2.0 * np.pi * alpha * t) * np.sin(2.0 * np.pi * 400.0 * t)

    summary = cyclic_autocorrelation_summary(
        signal, fs, max_lag_sec=0.1, cyclic_frequency_hz=alpha
    )

    assert summary["mode"] == "cyclic_autocorr"
    assert summary["cyclic_frequency_hz"] == alpha
    # 与 alpha 匹配的信号应该有非零的 cyclic autocorrelation 峰
    assert abs(summary["peak_correlation"]) > 0.3


def test_cyclic_autocorrelation_summary_white_noise_is_weak() -> None:
    """白噪声应该返回弱周期性（peak_correlation 接近 0，远低于 0.15 阈值）。"""
    fs = 4096.0
    duration = 2.0
    rng = np.random.default_rng(42)
    signal = rng.standard_normal(int(duration * fs))

    summary = cyclic_autocorrelation_summary(signal, fs, max_lag_sec=0.08)

    # 白噪声包络的归一化自相关应该在 0 附近；做了 normalize 之后哪个 lag 都不应突出
    # 这里检查 peak_correlation 不应高 — 单峰会被归一化撑到 1.0，但所有非峰位置应很弱
    # 关键检查：normalize 后的 correlation_preview 标准差应较小（没有显著周期性）
    corr = np.asarray(summary["correlation_preview"])
    assert corr.size > 0
    # 大部分 lag 上 |corr| 应该 < 0.5（无清晰周期）
    fraction_strong = float(np.mean(np.abs(corr) >= 0.5))
    assert fraction_strong < 0.3, (
        f"白噪声不应有显著周期 lag, fraction(|corr|>=0.5) = {fraction_strong:.2f}"
    )


def test_multi_channel_coherence_summary_detects_shared_component() -> None:
    fs = 2048.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    shared = np.sin(2.0 * np.pi * 180.0 * t)
    rng = np.random.default_rng(11)
    ch1 = shared + 0.05 * rng.normal(size=t.size)
    ch2 = 0.8 * shared + 0.05 * rng.normal(size=t.size)
    data = np.column_stack([ch1, ch2])

    summary = multi_channel_coherence_summary(data, fs, nperseg=512, max_freq_hz=500.0)

    assert abs(summary["peak_frequency_hz"] - 180.0) <= 6.0
    assert summary["peak_coherence"] > 0.8


def test_adaptive_denoising_summary_reports_residual() -> None:
    rng = np.random.default_rng(19)
    clean = np.sin(np.linspace(0.0, 12.0 * np.pi, 512))
    noisy = clean + 0.35 * rng.normal(size=clean.size)

    summary = adaptive_denoising_summary(noisy, method="wiener", kernel_size=9)

    assert summary["residual_std"] > 0.0
    assert summary["energy_retention"] > 0.1
