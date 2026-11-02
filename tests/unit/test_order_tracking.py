from __future__ import annotations

import numpy as np

from dsp.order_tracking import (
    computed_order_tracking_summary,
    phase_from_rpm,
    planetary_tsa_summary,
    tacholess_order_tracking_summary,
    vold_kalman_filter_summary,
)


def test_computed_order_tracking_tracks_target_order_under_speed_variation() -> None:
    fs = 4096.0
    duration = 3.0
    t = np.arange(0.0, duration, 1.0 / fs)
    rpm = 900.0 + 180.0 * np.sin(2.0 * np.pi * 0.4 * t)
    target_order = 6.0
    phase = phase_from_rpm(rpm, fs, target_order=target_order)
    signal = np.sin(phase)

    summary = computed_order_tracking_summary(signal, rpm, fs, target_orders=[target_order, 3.0], window_sec=0.5)

    assert summary["tracking_quality"] in {"variable_speed_tracked", "high_speed_variation"}
    assert summary["order_statistics"]["6"]["mean_amplitude"] > summary["order_statistics"]["3"]["mean_amplitude"]
    assert summary["order_statistics"]["6"]["max_amplitude"] > 0.3


def test_tacholess_order_tracking_estimates_rpm_from_dominant_ridge() -> None:
    fs = 2048.0
    duration = 3.0
    t = np.arange(0.0, duration, 1.0 / fs)
    reference_order = 2.0
    rpm_true = 900.0
    frequency_hz = rpm_true / 60.0 * reference_order
    signal = np.sin(2.0 * np.pi * frequency_hz * t)

    summary = tacholess_order_tracking_summary(
        signal,
        fs,
        min_hz=10.0,
        max_hz=80.0,
        reference_order=reference_order,
        window_sec=0.5,
    )

    assert abs(float(np.median(summary["rpm_curve"])) - rpm_true) <= 80.0
    assert summary["estimated_speed_confidence"] > 0.4


def test_vold_kalman_filter_summary_separates_order_component() -> None:
    fs = 4096.0
    duration = 2.0
    t = np.arange(0.0, duration, 1.0 / fs)
    rpm = np.full_like(t, 1200.0)
    target_order = 4.0
    target = np.sin(phase_from_rpm(rpm, fs, target_order=target_order))
    other = 0.35 * np.sin(phase_from_rpm(rpm, fs, target_order=9.0))
    signal = target + other

    summary = vold_kalman_filter_summary(signal, rpm, fs, target_order=target_order, smooth_window_sec=0.1)

    assert summary["component_energy_ratio"] > 0.25
    assert summary["residual_energy_ratio"] < 0.8
    assert len(summary["component_signal"]) == signal.size


def test_planetary_tsa_summary_reports_missing_context() -> None:
    signal = np.ones(512)

    summary = planetary_tsa_summary(signal, samples_per_cycle=64)

    assert summary["status"] == "insufficient_context"
    assert "planet_count" in summary["missing_inputs"]


def test_planetary_tsa_summary_computes_phase_averages() -> None:
    samples_per_cycle = 64
    planet_count = 4
    cycle_count = 12
    base = np.sin(np.linspace(0.0, 2.0 * np.pi, samples_per_cycle, endpoint=False))
    signal = np.tile(base, cycle_count)

    summary = planetary_tsa_summary(signal, samples_per_cycle=samples_per_cycle, planet_count=planet_count)

    assert summary["status"] == "computed"
    assert summary["cycle_count"] == cycle_count
    assert len(summary["planet_rms"]) == planet_count
    assert summary["repeatability_score"] > 0.9
