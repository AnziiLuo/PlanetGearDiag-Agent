"""PoC v2 修复回归测试: ParameterAgent.build_parameter_plan 的 user_overrides 必须真透传给 ParameterResolver.

背景 (见 `案例分析_v2.md` §8.3): 修复前 ParameterAgent 写死 ``user_overrides=None``, LLM 的 params override
只在 agentic_controller 层面后合并, 无法走到 BandParameterBuilder / SpectralParameterBuilder 的
"user" 优先级分支. 修复后, LLM 写 ``params={"low_hz": 500, "high_hz": 1000}`` 或嵌套的
``params={"band": {...}}`` 都能正确命中 user 优先级.
"""
from __future__ import annotations

from agents.parameter_agent import ParameterAgent
from llm.providers.mock_provider import MockLLMProvider
from parameterization.parameter_resolver import ParameterResolver
from parameterization.parameter_validator import ParameterValidator


class _FakeSignal:
    signal_id = "SIG_OV1"
    sampling_rate_hz = 20000.0
    duration_sec = 2.0
    channel_names = ["CH1"]


class _FakeRepo:
    def get(self, _):
        return _FakeSignal()


def _make_agent() -> ParameterAgent:
    return ParameterAgent(
        MockLLMProvider(),
        resolver=ParameterResolver(),
        validator=ParameterValidator(),
    )


def test_envelope_flat_override_hits_user_priority():
    """LLM 给扁平 low_hz/high_hz 应当归一化为嵌套 band 并走 user 优先级."""
    agent = _make_agent()
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR_OV1",
        step_index=1,
        skill_name="envelope_spectrum",
        diagnostic_question="override test",
        signal_ids=["SIG_OV1"],
        usable_segment_ids=["SEG1"],
        signal_repository=_FakeRepo(),
        blackboard_summary=None,
        user_overrides={"low_hz": 500.0, "high_hz": 1000.0},
    )
    assert plan.parameters["low_hz"] == 500.0
    assert plan.parameters["high_hz"] == 1000.0
    # Source 字段应标记为 user, 证明走了 BandParameterBuilder 的 user 分支
    band_src = next((s for s in plan.parameter_sources if s.name == "band"), None)
    assert band_src is not None, "no band source found"
    assert band_src.source == "user", f"band source should be 'user', got {band_src.source!r}"
    # 并且不触发 human confirmation (user 优先级置信度高)
    assert plan.requires_human_confirmation is False


def test_envelope_nested_band_override_also_works():
    """LLM 给嵌套 band dict 也应正常工作 (已经是 BandParameterBuilder 期望的 schema)."""
    agent = _make_agent()
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR_OV2",
        step_index=1,
        skill_name="envelope_spectrum",
        diagnostic_question="override test",
        signal_ids=["SIG_OV1"],
        usable_segment_ids=["SEG1"],
        signal_repository=_FakeRepo(),
        blackboard_summary=None,
        user_overrides={"band": {"low_hz": 800.0, "high_hz": 1600.0}},
    )
    assert plan.parameters["low_hz"] == 800.0
    assert plan.parameters["high_hz"] == 1600.0
    band_src = next((s for s in plan.parameter_sources if s.name == "band"), None)
    assert band_src is not None
    assert band_src.source == "user"


def test_no_override_still_uses_smart_defaults():
    """user_overrides=None (旧行为) 仍然工作, 只是走不到 user 优先级."""
    agent = _make_agent()
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR_OV3",
        step_index=1,
        skill_name="envelope_spectrum",
        diagnostic_question="no override",
        signal_ids=["SIG_OV1"],
        usable_segment_ids=["SEG1"],
        signal_repository=_FakeRepo(),
        blackboard_summary=None,
        # 不传 user_overrides
    )
    # 无上下文且无 user override, 应落到 unsafe_default 并 requires_human
    band_src = next((s for s in plan.parameter_sources if s.name == "band"), None)
    assert band_src is not None
    assert band_src.source == "default", f"without overrides + no evidence, should be 'default', got {band_src.source}"
    assert plan.requires_human_confirmation is True


def test_user_overrides_beats_fast_kurtogram_context():
    """用户 override 必须压过 fast_kurtogram 先验, 不被 Resolver 的 builder 默认值覆盖."""
    agent = _make_agent()
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR_OV4",
        step_index=1,
        skill_name="envelope_spectrum",
        diagnostic_question="beats fast_kurtogram",
        signal_ids=["SIG_OV1"],
        usable_segment_ids=["SEG1"],
        signal_repository=_FakeRepo(),
        blackboard_summary={
            "session_id": "DS_X",
            "latest_recommended_bands": {
                "fast_kurtogram": {"low_hz": 3000.0, "high_hz": 6000.0, "confidence": 0.74},
            },
        },
        user_overrides={"low_hz": 200.0, "high_hz": 400.0},
    )
    # user 优先级 > fast_kurtogram, 最终 band 应取 user 值
    assert plan.parameters["low_hz"] == 200.0
    assert plan.parameters["high_hz"] == 400.0
    band_src = next((s for s in plan.parameter_sources if s.name == "band"), None)
    assert band_src.source == "user"


def test_envelope_default_hardcode_removed():
    """Regression: 原来 ParameterAgent 里有 envelope_spectrum low=1200/high=2400 硬编码, 已移除.

    当数据完全没有 context 且无 user override 时, band 应走 ParameterResolver 的 unsafe_default
    (0.4~0.85 Nyquist), 而不是硬编码的 1200-2400.
    """
    agent = _make_agent()
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR_OV5",
        step_index=1,
        skill_name="envelope_spectrum",
        diagnostic_question="dead code check",
        signal_ids=["SIG_OV1"],
        usable_segment_ids=["SEG1"],
        signal_repository=_FakeRepo(),
        blackboard_summary=None,
    )
    # Nyquist = 10000. unsafe_default: low = max(100, 0.4*10000)=4000, high=min(0.9*10000, 0.85*10000)=8500
    # 与旧的硬编码 1200 / 2400 都不一样
    assert plan.parameters["low_hz"] == 4000.0
    assert plan.parameters["high_hz"] == 8500.0
