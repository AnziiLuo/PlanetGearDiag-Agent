from __future__ import annotations

import numpy as np

from dsp.envelope_enhancement import (
    estimate_period_samples,
    mckd_enhancement_summary,
    momeda_enhancement_summary,
    resonance_demodulation_summary,
)


def test_resonance_demodulation_recovers_modulation_frequency() -> None:
    fs = 10000.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    carrier_hz = 1800.0
    modulation_hz = 45.0
    signal = (1.0 + 0.5 * np.sin(2.0 * np.pi * modulation_hz * t)) * np.sin(2.0 * np.pi * carrier_hz * t)

    summary = resonance_demodulation_summary(signal, fs, low_hz=1200.0, high_hz=2400.0, max_modulation_hz=200.0)

    assert abs(summary["dominant_modulation_hz"] - modulation_hz) <= 2.0
    assert summary["peak_to_median_ratio"] > 10.0


def _periodic_impulse_signal() -> tuple[np.ndarray, float, float]:
    fs = 4096.0
    duration = 3.0
    impulse_rate_hz = 32.0
    t = np.arange(0.0, duration, 1.0 / fs)
    rng = np.random.default_rng(3)
    signal = 0.2 * rng.normal(size=t.size)
    for impulse_time in np.arange(0.2, duration, 1.0 / impulse_rate_hz):
        tau = np.clip(t - impulse_time, 0.0, None)
        burst = np.exp(-180.0 * tau) * np.sin(2.0 * np.pi * 900.0 * tau)
        burst[t < impulse_time] = 0.0
        signal += burst
    return signal, fs, impulse_rate_hz


def test_estimate_period_samples_recovers_periodic_impulse_rate() -> None:
    signal, fs, impulse_rate_hz = _periodic_impulse_signal()

    period = estimate_period_samples(signal, fs, min_hz=10.0, max_hz=80.0)

    assert period is not None
    assert abs(period - round(fs / impulse_rate_hz)) <= 2


def test_mckd_summary_improves_correlated_kurtosis() -> None:
    signal, fs, impulse_rate_hz = _periodic_impulse_signal()

    summary = mckd_enhancement_summary(signal, fs, period_hz=impulse_rate_hz)

    assert summary["period_hz"] == impulse_rate_hz
    assert summary["correlated_kurtosis_improvement"] > 1.2
    assert summary["output_correlated_kurtosis"] > summary["input_correlated_kurtosis"]


def test_momeda_summary_builds_periodic_target_projection() -> None:
    signal, fs, impulse_rate_hz = _periodic_impulse_signal()

    summary = momeda_enhancement_summary(signal, fs, period_hz=impulse_rate_hz)

    assert summary["period_hz"] == impulse_rate_hz
    assert summary["target_impulse_count"] > 3
    assert summary["target_contrast"] > 1.5
    assert summary["output_kurtosis"] > summary["input_kurtosis"]
