"""test saturation."""
import numpy as np

from dsp.quality import compute_saturation_metrics


def test_saturation_clean_random_signal_is_not_saturated():
    rng = np.random.default_rng(0)
    data = rng.normal(size=(2000, 1))
    metrics = compute_saturation_metrics(data)
    assert metrics["saturation_flag"] is False
    assert metrics["quality_level"] == "good"


def test_saturation_constant_signal_is_flagged():
    metrics = compute_saturation_metrics(np.ones((200, 1)))
    assert metrics["saturation_flag"] is True
    assert metrics["flatline_ratio"] >= 0.5


def test_saturation_two_sided_clipped_signal_is_flagged():
    rng = np.random.default_rng(0)
    raw = rng.normal(size=(2000, 1))
    raw[raw > 0.5] = 0.5
    raw[raw < -0.5] = -0.5
    metrics = compute_saturation_metrics(raw)
    assert metrics["saturation_flag"] is True


def test_saturation_zero_signal_is_treated_as_flatline():
    metrics = compute_saturation_metrics(np.zeros((10, 1)))
    assert metrics["saturation_flag"] is True
    assert metrics["flatline_ratio"] == 1.0
