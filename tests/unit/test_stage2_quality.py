import numpy as np

from dsp.quality import compute_missing_metrics, compute_sampling_metrics, compute_saturation_metrics
from dsp.stationarity import compute_stationarity


def test_sampling_check_metrics() -> None:
    metrics = compute_sampling_metrics(sample_count=51200, sampling_rate_hz=51200)
    assert metrics["sampling_sufficient"] is True


def test_saturation_check_metrics() -> None:
    data = np.array([[1.0], [1.0], [1.0], [1.0]])
    metrics = compute_saturation_metrics(data)
    assert metrics["saturation_flag"] is True


def test_stationarity_check_metrics() -> None:
    data = np.ones((200, 1))
    metrics = compute_stationarity(data, sample_rate_hz=100.0, window_sec=1.0)
    assert metrics["stationarity_level"] in {"stationary", "unknown"}


def test_missing_value_metrics() -> None:
    data = np.array([[1.0], [np.nan], [np.inf]])
    metrics = compute_missing_metrics(data)
    assert metrics["nan_count"] == 1
