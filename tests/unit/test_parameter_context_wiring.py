"""PR 1.5 regression tests: parameterization 8 个 context 字段必须真生效。

修复前的 bug：
- ContextAgent 只写 ``mesh_frequency_hz`` / ``reliability`` / ``sideband_count``，
  导致 ``SpectralParameterBuilder`` / ``OrderParameterBuilder`` 看不到
  ``gmf_harmonics_hz`` / ``gmf_orders`` / ``min_sideband_spacing_hz`` /
  ``default_reference_member``——所有"智能推断"分支永远走默认值。
- QualityAgent 只写 ``overall_quality`` / ``recommended_analysis_domain``，
  导致 ``OrderParameterBuilder`` / ``ParameterValidator`` 永远看到
  ``phase_curve_available=False``——整个阶次域路径在生产中阻塞。
- ``spectral_kurtosis`` / ``fast_kurtogram`` skill 不输出
  ``recommended_band``——``BandParameterBuilder`` 永远从 #1 跳到 #5
  unsafe default + ``requires_human=True``，所有 envelope 调用都触发 HumanGate。

本测试验证修复后：
1. ContextAgent / QualityAgent 产生的 summary / quality_state 包含必要字段；
2. ParameterAgent._build_context 把这些字段平铺到 top-level；
3. SpectralParameterBuilder 走 ``theoretical_reference`` 分支；
4. BandParameterBuilder 拿到 ``spectral_kurtosis`` 推荐而不再 ``requires_human``；
5. OrderParameterBuilder + ParameterValidator 在 ``phase_curve_available=True``
   时不再阻塞 order_spectrum。
"""

from __future__ import annotations

from agents.parameter_agent import ParameterAgent
from llm.providers.mock_provider import MockLLMProvider
from parameterization.band_parameter_builder import BandParameterBuilder
from parameterization.order_parameter_builder import OrderParameterBuilder
from parameterization.parameter_resolver import ParameterResolver
from parameterization.parameter_validator import ParameterValidator
from parameterization.spectral_parameter_builder import SpectralParameterBuilder


class _FakeSignal:
    signal_id = "SIG1"
    sampling_rate_hz = 25600.0
    duration_sec = 4.0
    channel_names = ["CH1"]


class _FakeRepo:
    def get(self, _):
        return _FakeSignal()


def _summary_with_8_fields() -> dict[str, object]:
    """模拟 ContextAgent + QualityAgent + recent envelope evidence 的产物。"""
    return {
        "session_id": "DS_pr15",
        "user_goal": "diag",
        "quality_state": {
            "overall_quality": "good",
            "phase_curve_available": True,
            "speed_variation_score": 1.5,
            "speed_variation": {
                "is_variable_speed": False,
                "variation_percent": 1.5,
                "mean_rpm": 1500.0,
            },
        },
        "theoretical_reference_summary": {
            "reliability": "high",
            "mesh_frequency_hz": 700.0,
            "sideband_count": 4,
            "gmf_harmonics_hz": [700.0, 1400.0, 2100.0, 2800.0, 3500.0],
            "gmf_orders": [1.0, 2.0, 3.0, 4.0, 5.0],
            "min_sideband_spacing_hz": 25.0,
            "default_reference_member": "sun",
        },
        "latest_recommended_bands": {
            "spectral_kurtosis": {"low_hz": 3000.0, "high_hz": 6000.0, "confidence": 0.72},
            "fast_kurtogram": {"low_hz": 4000.0, "high_hz": 7000.0, "confidence": 0.74},
        },
    }


# ---------------------------------------------------------------------------
# _build_context flattening
# ---------------------------------------------------------------------------


def test_build_context_flattens_theoretical_reference_summary():
    summary = _summary_with_8_fields()
    ctx = ParameterAgent._build_context(_FakeSignal(), summary, ["SEG1"], "q?")
    # 4 个 theoretical 字段必须 top-level
    assert ctx["gmf_harmonics_hz"] == [700.0, 1400.0, 2100.0, 2800.0, 3500.0]
    assert ctx["gmf_orders"] == [1.0, 2.0, 3.0, 4.0, 5.0]
    assert ctx["min_sideband_spacing_hz"] == 25.0
    assert ctx["default_reference_member"] == "sun"


def test_build_context_flattens_recommended_bands():
    summary = _summary_with_8_fields()
    ctx = ParameterAgent._build_context(_FakeSignal(), summary, [], "q?")
    sk = ctx["spectral_kurtosis_recommended_band"]
    assert sk["low_hz"] == 3000.0 and sk["high_hz"] == 6000.0
    kg = ctx["fast_kurtogram_best_band"]
    assert kg["low_hz"] == 4000.0 and kg["high_hz"] == 7000.0


def test_build_context_falls_back_when_summary_missing():
    """blackboard_summary 不含 PR 1.5 字段时不应 KeyError。"""
    ctx = ParameterAgent._build_context(_FakeSignal(), {"quality_state": {}, "theoretical_reference_summary": {}}, [], "q?")
    assert ctx.get("gmf_harmonics_hz", []) == []
    assert ctx.get("default_reference_member", "input_member") == "input_member"
    # 不存在 key 也接受
    assert "spectral_kurtosis_recommended_band" not in ctx


# ---------------------------------------------------------------------------
# Builder smart branches actually fire
# ---------------------------------------------------------------------------


def test_spectral_builder_uses_theoretical_reference_for_max_freq():
    """有 gmf_harmonics_hz 时，max_freq_hz = min(nyquist*0.9, max_gmf*1.2)，source=theoretical_reference."""
    summary = _summary_with_8_fields()
    ctx = ParameterAgent._build_context(_FakeSignal(), summary, [], "q?")
    spec = SpectralParameterBuilder().build(ctx, "welch_psd")
    # nyquist = 12800, max_gmf=3500, max_gmf*1.2 = 4200
    assert abs(spec.max_freq_hz - 4200.0) < 1e-6
    assert spec.sources["max_freq_hz"] == "theoretical_reference"


def test_spectral_builder_uses_min_spacing_for_nperseg():
    """有 min_sideband_spacing_hz 时，nperseg = round(fs/(spacing/3))。"""
    summary = _summary_with_8_fields()
    ctx = ParameterAgent._build_context(_FakeSignal(), summary, [], "q?")
    spec = SpectralParameterBuilder().build(ctx, "welch_psd")
    # fs=25600, target_resolution = 25/3 ≈ 8.33, nperseg ≈ 3072 → clipped to <=16384
    assert spec.nperseg >= 256  # 比 default 1024 更严格
    assert spec.nperseg != SpectralParameterBuilder.DEFAULT_NPERSEG or spec.nperseg == 3072


def test_gmf_sideband_builder_uses_long_window_for_low_spacing():
    ctx = {
        "sampling_rate_hz": 20000.0,
        "min_sideband_spacing_hz": 2.4286,
        "segment_length_samples": 2_400_000,
    }
    spec = SpectralParameterBuilder().build(ctx, "gmf_sideband_detector")
    assert spec.nperseg >= 65536


def test_peak_matcher_uses_long_window_for_low_sideband_spacing():
    ctx = {
        "sampling_rate_hz": 20000.0,
        "min_sideband_spacing_hz": 2.4286,
        "segment_length_samples": 2_400_000,
    }
    spec = SpectralParameterBuilder().build(ctx, "peak_to_theory_matcher")
    assert spec.nperseg >= 65536


def test_band_builder_uses_spectral_kurtosis_recommended_band():
    """有 spectral_kurtosis_recommended_band 时不再 requires_human=True。"""
    summary = _summary_with_8_fields()
    ctx = ParameterAgent._build_context(_FakeSignal(), summary, [], "q?")
    band = BandParameterBuilder().build(ctx, "envelope_spectrum")
    assert band.source == "spectral_kurtosis"
    assert band.low_hz == 3000.0
    assert band.high_hz == 6000.0
    assert band.requires_human is False


def test_band_builder_falls_back_to_unsafe_default_when_no_recommendation():
    """没有 recommended_band 时仍应走 default + requires_human=True。"""
    summary = {
        "session_id": "DS",
        "quality_state": {},
        "theoretical_reference_summary": {},
    }
    ctx = ParameterAgent._build_context(_FakeSignal(), summary, [], "q?")
    band = BandParameterBuilder().build(ctx, "envelope_spectrum")
    assert band.source == "default"
    assert band.requires_human is True


def test_order_builder_uses_gmf_orders_for_order_max():
    """有 gmf_orders 时，order_max = min(spr/2, max_order*2)，source=theoretical_reference."""
    summary = _summary_with_8_fields()
    ctx = ParameterAgent._build_context(_FakeSignal(), summary, [], "q?")
    order = OrderParameterBuilder().build(ctx, "order_spectrum")
    # gmf_orders max=5, top*2=10, spr=1024 → order_max=10
    assert order.order_max == 10.0
    assert order.sources["order_max"] == "theoretical_reference"


def test_order_builder_uses_default_reference_member():
    summary = _summary_with_8_fields()
    ctx = ParameterAgent._build_context(_FakeSignal(), summary, [], "q?")
    order = OrderParameterBuilder().build(ctx, "order_spectrum")
    assert order.reference_member == "sun"


# ---------------------------------------------------------------------------
# End-to-end ParameterAgent: envelope no longer blocks HumanGate
# ---------------------------------------------------------------------------


def test_parameter_agent_envelope_no_human_gate_with_recommended_band():
    """envelope_spectrum 在 spectral_kurtosis_recommended_band 存在时不再
    触发 HumanGate（修复前永远 requires_human=True）。"""
    agent = ParameterAgent(MockLLMProvider(), resolver=ParameterResolver(), validator=ParameterValidator())
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR_pr15a",
        step_index=1,
        skill_name="envelope_spectrum",
        diagnostic_question="impulses?",
        signal_ids=["SIG1"],
        usable_segment_ids=["SEG1"],
        signal_repository=_FakeRepo(),
        blackboard_summary=_summary_with_8_fields(),
    )
    assert plan.requires_human_confirmation is False, (
        "envelope_spectrum should NOT trigger HumanGate when spectral_kurtosis recommends a band"
    )
    band_source = next((src for src in plan.parameter_sources if src.name == "band"), None)
    assert band_source is not None
    # ParameterResolver._cast_source 把 spectral_kurtosis 压扁成 previous_tool_result
    # （阶段 3 PR 3.x 才解除该压扁；这里仅验证不再走 default）
    assert band_source.source != "default"


def test_parameter_agent_order_passes_validation_when_phase_curve_available():
    """order_spectrum 在 phase_curve_available=True 时 validation_passed=True
    （修复前永远 False，整个阶次域路径在生产中阻塞）。"""
    agent = ParameterAgent(MockLLMProvider(), resolver=ParameterResolver(), validator=ParameterValidator())
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR_pr15b",
        step_index=2,
        skill_name="order_spectrum",
        diagnostic_question="order family?",
        signal_ids=["SIG1"],
        usable_segment_ids=["SEG1"],
        signal_repository=_FakeRepo(),
        blackboard_summary=_summary_with_8_fields(),
    )
    assert plan.validation_passed is True, (
        "order_spectrum should pass validation when phase_curve_available=True"
    )
    assert not any(
        issue.field == "phase_curve" for issue in plan.structured_validation_issues
    ), "no phase_curve high-severity issue when tachometer phase curve is available"


# ---------------------------------------------------------------------------
# Quality-state writers (skills + dsp helpers)
# ---------------------------------------------------------------------------


def test_evaluate_tachometer_exposes_phase_curve_available():
    from dsp.tachometer import evaluate_tachometer
    from schemas.tachometer_schema import TachometerRecord

    # 没有 record → phase_curve_available=False
    metrics_none = evaluate_tachometer(None)
    assert metrics_none["phase_curve_available"] is False
    assert metrics_none["mean_rpm"] == 0.0

    # 完好 rpm 序列 → phase_curve_available=True
    record = TachometerRecord(
        tachometer_id="TACH1",
        signal_id="SIG1",
        rpm_series=[1500.0, 1502.0, 1498.0, 1501.0],
        time_series_sec=[0.0, 0.1, 0.2, 0.3],
    )
    metrics_good = evaluate_tachometer(record)
    assert metrics_good["available"] is True
    assert metrics_good["phase_curve_available"] is True
    assert metrics_good["mean_rpm"] > 1000.0


def test_evaluate_speed_variation_exposes_variation_percent_and_mean_rpm():
    from dsp.speed import evaluate_speed_variation
    from schemas.tachometer_schema import TachometerRecord

    record = TachometerRecord(
        tachometer_id="TACH2",
        signal_id="SIG1",
        rpm_series=[1000.0, 1100.0, 900.0, 1050.0],
        time_series_sec=[0.0, 0.1, 0.2, 0.3],
    )
    metrics = evaluate_speed_variation(record)
    assert metrics["mean_rpm"] > 0
    assert "is_variable_speed" in metrics
    assert "variation_percent" in metrics
    # std/mean → percent；具体阈值不强制，只保证字段存在 + 类型正确
    assert isinstance(metrics["variation_percent"], float)
