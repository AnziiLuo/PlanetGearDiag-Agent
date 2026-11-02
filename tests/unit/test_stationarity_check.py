"""test stationarity (dsp.stationarity.compute_stationarity)."""
import numpy as np

from dsp.stationarity import compute_stationarity


def test_stationarity_constant_amplitude_is_stationary_or_unknown():
    metrics = compute_stationarity(np.ones((1000, 1)), sample_rate_hz=100.0, window_sec=0.1)
    assert metrics["stationarity_level"] in {"stationary", "unknown"}


def test_stationarity_amplitude_change_is_non_stationary():
    a = np.ones(500)
    b = np.ones(500) * 5.0
    data = np.concatenate([a, b]).reshape(-1, 1)
    metrics = compute_stationarity(data, sample_rate_hz=100.0, window_sec=0.5)
    assert metrics["stationarity_level"] in {"quasi_stationary", "non_stationary"}


def test_stationarity_too_short_signal_falls_back_to_unknown():
    metrics = compute_stationarity(np.zeros((10, 1)), sample_rate_hz=100.0, window_sec=1.0)
    assert metrics["stationarity_level"] == "unknown"
    assert "time_domain" in metrics["recommended_analysis_domain"]
