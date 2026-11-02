"""test sampling check (dsp.quality.compute_sampling_metrics)."""
from dsp.quality import compute_sampling_metrics


def test_sampling_check_high_quality():
    metrics = compute_sampling_metrics(sample_count=51200, sampling_rate_hz=51200)
    assert metrics["sampling_sufficient"] is True
    assert metrics["quality_level"] == "good"
    assert metrics["nyquist_hz"] == 25600


def test_sampling_check_short_duration_is_poor():
    metrics = compute_sampling_metrics(sample_count=100, sampling_rate_hz=51200)
    assert metrics["sampling_sufficient"] is False
    assert metrics["quality_level"] == "poor"


def test_sampling_check_zero_sample_rate_is_poor():
    metrics = compute_sampling_metrics(sample_count=0, sampling_rate_hz=0.0)
    assert metrics["sampling_sufficient"] is False
    assert metrics["frequency_resolution_hz"] == 0.0
