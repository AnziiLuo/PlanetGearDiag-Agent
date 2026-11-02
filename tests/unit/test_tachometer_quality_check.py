"""阶段 2 单元测试：``evaluate_tachometer`` (dsp/tachometer.py)。

直接测试 dsp 函数，避免 SkillExecutionContext 装配开销；这些断言对应
《阶段二规划.md》18.7 的"均匀脉冲 → quality_level=good"用例。
"""
from __future__ import annotations

import numpy as np

from dsp.tachometer import evaluate_tachometer
from schemas.tachometer_schema import TachometerRecord


def test_tachometer_quality_unavailable_when_record_is_none() -> None:
    """无 record → available=False，quality_level=unknown。"""
    metrics = evaluate_tachometer(None)
    assert metrics["available"] is False
    assert metrics["quality_level"] == "unknown"
    assert metrics["sample_count"] == 0


def test_tachometer_quality_unavailable_when_rpm_series_empty() -> None:
    """rpm_series 空 → 同 None 行为，避免假装可用。"""
    record = TachometerRecord(
        tachometer_id="TACH_001",
        signal_id="SIG_001",
        sampling_rate_hz=100.0,
        rpm_series=[],
        time_series_sec=[],
    )
    metrics = evaluate_tachometer(record)
    assert metrics["available"] is False


def test_tachometer_quality_good_for_clean_pulses() -> None:
    """匀速 1800 rpm 的转速序列应判为 good，无 warning。"""
    record = TachometerRecord(
        tachometer_id="TACH_002",
        signal_id="SIG_002",
        sampling_rate_hz=100.0,
        rpm_series=[1800.0] * 200,
        time_series_sec=list(np.linspace(0, 2.0, 200)),
    )
    metrics = evaluate_tachometer(record)
    assert metrics["available"] is True
    assert metrics["quality_level"] == "good"
    assert metrics["sample_count"] == 200
    assert metrics["warnings"] == []


def test_tachometer_quality_poor_when_invalid_values_present() -> None:
    """rpm 含 NaN/Inf 时应判 poor 并附 warning。"""
    record = TachometerRecord(
        tachometer_id="TACH_003",
        signal_id="SIG_003",
        sampling_rate_hz=100.0,
        rpm_series=[1800.0, float("nan"), float("inf")],
        time_series_sec=[0.0, 0.01, 0.02],
    )
    metrics = evaluate_tachometer(record)
    assert metrics["available"] is True
    assert metrics["quality_level"] == "poor"
    assert metrics["warnings"], "NaN/Inf 必须产生 warning"
