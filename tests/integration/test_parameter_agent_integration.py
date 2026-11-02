from __future__ import annotations

from agents.parameter_agent import ParameterAgent
from llm.providers.mock_provider import MockLLMProvider
from parameterization.parameter_resolver import ParameterResolver
from parameterization.parameter_validator import ParameterValidator


class _FakeSignal:
    signal_id = "SIG1"
    sampling_rate_hz = 4096.0
    duration_sec = 2.0
    channel_names = ["CH1"]


class _FakeRepo:
    def get(self, _):
        return _FakeSignal()


def test_parameter_agent_emits_parameter_sources_for_envelope():
    agent = ParameterAgent(MockLLMProvider(), resolver=ParameterResolver(), validator=ParameterValidator())
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR1",
        step_index=1,
        skill_name="envelope_spectrum",
        diagnostic_question="impulses?",
        signal_ids=["SIG1"],
        usable_segment_ids=["SEG1"],
        signal_repository=_FakeRepo(),
        blackboard_summary={"quality_state": {}, "theoretical_reference_summary": {}},
    )
    assert plan.parameter_sources
    assert any(src.name == "band" for src in plan.parameter_sources)
    assert plan.requires_human_confirmation is True


def test_parameter_agent_validates_order_skill_without_phase_curve():
    agent = ParameterAgent(MockLLMProvider(), resolver=ParameterResolver(), validator=ParameterValidator())
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR1",
        step_index=2,
        skill_name="order_spectrum",
        diagnostic_question="order family?",
        signal_ids=["SIG1"],
        usable_segment_ids=[],
        signal_repository=_FakeRepo(),
        blackboard_summary={"quality_state": {"phase_curve_available": False}},
    )
    assert plan.validation_passed is False
    assert any(issue.field == "phase_curve" for issue in plan.structured_validation_issues)
