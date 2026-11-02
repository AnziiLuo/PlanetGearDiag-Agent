from __future__ import annotations

from parameterization.parameter_validator import ParameterValidator


def test_validator_flags_envelope_band_above_nyquist():
    issues = ParameterValidator().validate(
        skill_name="envelope_spectrum",
        parameters={"low_hz": 100.0, "high_hz": 9000.0},
        context={"sampling_rate_hz": 16000.0},
    )
    assert any(issue.field == "band.high_hz" and issue.severity == "high" for issue in issues)


def test_validator_flags_envelope_missing_band():
    issues = ParameterValidator().validate(
        skill_name="envelope_spectrum",
        parameters={},
        context={"sampling_rate_hz": 4096.0},
    )
    assert any(issue.field == "band" and issue.severity == "high" for issue in issues)


def test_validator_requires_phase_curve_for_order():
    issues = ParameterValidator().validate(
        skill_name="order_spectrum",
        parameters={"samples_per_revolution": 1024, "order_max": 50.0},
        context={"sampling_rate_hz": 4096.0, "quality_state": {"phase_curve_available": False}},
    )
    assert any(issue.field == "phase_curve" for issue in issues)


def test_validator_passes_for_sane_welch_params():
    issues = ParameterValidator().validate(
        skill_name="welch_psd",
        parameters={"nperseg": 1024, "max_freq_hz": 1000.0},
        context={"sampling_rate_hz": 4096.0},
    )
    assert all(issue.severity != "high" for issue in issues)
