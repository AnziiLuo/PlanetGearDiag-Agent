from __future__ import annotations

import numpy as np

from dsp.trend import baseline_compare_summary, change_point_summary, robust_anomaly_summary, trend_summary


def test_baseline_compare_detects_within_record_rms_shift() -> None:
    data = np.concatenate([np.ones(500), np.ones(500) * 3.0])

    summary = baseline_compare_summary(data, 100.0, baseline_fraction=0.4, relative_tolerance=0.2)

    assert summary["baseline_deviation_score"] > 1.0
    assert "rms" in summary["changed_features"]
    assert summary["abnormality_confidence"] > 0.0


def test_robust_anomaly_summary_flags_impulsive_window() -> None:
    data = np.ones(1000)
    data[450:460] += 20.0

    summary = robust_anomaly_summary(data, 100.0, window_sec=0.5, stride_sec=0.25)

    assert summary["window_count"] > 3
    assert summary["robust_anomaly_score"] > 3.0
    assert summary["top_anomalous_windows"]


def test_change_point_summary_detects_mean_shift() -> None:
    data = np.concatenate([np.ones(800), np.ones(800) * 4.0])

    summary = change_point_summary(data, 100.0, window_sec=0.5, stride_sec=0.5, feature="rms")

    assert summary["change_detected"] is True
    assert 6.0 <= summary["change_point_time_sec"] <= 10.0
    assert summary["change_score"] > 3.0


def test_trend_summary_reports_increasing_rms() -> None:
    t = np.linspace(0.0, 1.0, 2000)
    carrier = np.sin(2.0 * np.pi * 10.0 * t)
    data = (1.0 + 2.0 * t) * carrier

    summary = trend_summary(data, 1000.0, window_sec=0.2, stride_sec=0.2)

    assert summary["rms_trend"]["direction"] == "increasing"
    assert summary["alarm_trend"] in {"increasing", "stable_or_mixed"}
