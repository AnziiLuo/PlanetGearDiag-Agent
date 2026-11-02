"""PR (envelope refactor P1) integration test: agentic_controller -> blackboard_summary helper -> ParameterAgent.

Scope: 验证 PoC controller (``agents/agentic_controller.py:_tool_call_skill``) 的
关键修复 — 它必须通过 ``build_compact_blackboard_summary`` 把
``latest_recommended_bands`` 注入 ``ParameterAgent``, 否则 ``envelope_spectrum``
的 ``BandParameterBuilder`` 永远走第 5 层 unsafe default.

修复前 bug:
- ``_tool_call_skill`` 只传 ``{session_id, user_goal, quality_state}``;
- 即便 LLM 上一步刚跑过 ``fast_kurtogram`` 且 ``observed.recommended_band`` 已落库,
  ``envelope_spectrum`` 的 ``parameter_plan.parameters.band_source`` 仍是 ``default``,
  ``requires_human_confirmation = True``;
- 这是 5/22-5/24 9 份 PoC 报告里 confidence 卡 low 的主因之一.

这里走"全集成 with fake repos"路线: 不实例化 ``AgenticController`` (依赖 LLM provider
+ DB session 过重), 而是按 controller 的精确调用顺序复现关键三步, 任何一步回归
此测试就失败.
"""

from __future__ import annotations

from typing import Any

from agents._blackboard_summary import build_compact_blackboard_summary
from agents.parameter_agent import ParameterAgent
from llm.providers.mock_provider import MockLLMProvider
from parameterization.parameter_resolver import ParameterResolver
from parameterization.parameter_validator import ParameterValidator


# ---------------------------------------------------------------------------
# Fakes mirroring real shapes
# ---------------------------------------------------------------------------


class _FakeSession:
    def __init__(self) -> None:
        self.session_id = "DS_poc_fastkurtogram"
        self.user_goal = "diagnose planetary gearbox"
        self.signal_ids = ["SIG1"]


class _FakeSignal:
    signal_id = "SIG1"
    sampling_rate_hz = 25600.0
    duration_sec = 4.0
    channel_names = ["CH1"]


class _FakeSignalRepo:
    def get(self, _signal_id: str) -> _FakeSignal:
        return _FakeSignal()


class _FakeBlackboard:
    quality_state: dict[str, Any] = {}
    theoretical_reference_summary: dict[str, Any] = {}
    contraindications: list[str] = []
    usable_segment_ids: list[str] = ["SEG1"]


class _FakeEvidence:
    def __init__(self, evidence_type: str, method: str, observed: dict[str, Any]) -> None:
        self.evidence_type = evidence_type
        self.method = method
        self.observed = observed


class _FakeEvidenceRepo:
    def __init__(self, evidences: list[_FakeEvidence]) -> None:
        self._evidences = evidences

    def list_by_session(self, _session_id: str) -> list[_FakeEvidence]:
        return list(self._evidences)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def _fast_kurtogram_evidence() -> _FakeEvidence:
    return _FakeEvidence(
        evidence_type="fast_kurtogram_band",
        method="fast_kurtogram",
        observed={
            "best_band_low_hz": 4200.0,
            "best_band_high_hz": 6800.0,
            "best_score": 9.6,
            "recommended_band": {
                "low_hz": 4200.0,
                "high_hz": 6800.0,
                "confidence": 0.74,
            },
        },
    )


def test_envelope_spectrum_picks_up_fast_kurtogram_band_through_poc_path():
    """复现 PoC controller 三步: helper -> ParameterAgent -> 检 band_source."""
    session = _FakeSession()
    blackboard = _FakeBlackboard()
    evidence_repo = _FakeEvidenceRepo([_fast_kurtogram_evidence()])

    # 第 1 步: 与 agentic_controller.py:697-702 相同的 helper 调用
    blackboard_summary = build_compact_blackboard_summary(
        session=session,
        blackboard=blackboard,
        hypotheses=[],
        evidence_repo=evidence_repo,
    )

    # 静态断言: latest_recommended_bands.fast_kurtogram 被正确提取
    bands = blackboard_summary["latest_recommended_bands"]
    assert "fast_kurtogram" in bands, (
        "helper 必须从 fast_kurtogram evidence 提取 recommended_band 到 latest_recommended_bands"
    )
    assert bands["fast_kurtogram"]["low_hz"] == 4200.0
    assert bands["fast_kurtogram"]["high_hz"] == 6800.0

    # 第 2 步: 与 agentic_controller.py:703-716 相同的 ParameterAgent 调用
    agent = ParameterAgent(
        MockLLMProvider(),
        resolver=ParameterResolver(),
        validator=ParameterValidator(),
    )
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR_poc_test",
        step_index=3,
        skill_name="envelope_spectrum",
        diagnostic_question="check sun fault periodic impulses",
        signal_ids=["SIG1"],
        usable_segment_ids=["SEG1"],
        signal_repository=_FakeSignalRepo(),
        blackboard_summary=blackboard_summary,
    )

    # 第 3 步: 修复合同 — envelope_spectrum 不再触发 HumanGate
    assert plan.requires_human_confirmation is False, (
        "envelope_spectrum 不应触发 HumanGate (PoC 修复回归): 有 fast_kurtogram recommended_band 时 "
        "BandParameterBuilder 应走第 3 层而不是第 5 层 unsafe default."
    )

    band_source = next((src for src in plan.parameter_sources if src.name == "band"), None)
    assert band_source is not None, "ParameterPlan 必须含 band 来源记录"
    assert band_source.source != "default", (
        f"band_source 必须是非 default (实际: {band_source.source}); "
        "如果仍是 default, 说明 build_compact_blackboard_summary 输出没流到 BandParameterBuilder."
    )


def test_envelope_spectrum_still_falls_back_when_no_band_evidence():
    """对照: 没有任何 SK/Kurtogram evidence 时仍应触发 HumanGate, 防止过度修复."""
    session = _FakeSession()
    blackboard_summary = build_compact_blackboard_summary(
        session=session,
        blackboard=_FakeBlackboard(),
        hypotheses=[],
        evidence_repo=_FakeEvidenceRepo([]),  # 空 evidence
    )
    assert blackboard_summary["latest_recommended_bands"] == {}

    agent = ParameterAgent(
        MockLLMProvider(),
        resolver=ParameterResolver(),
        validator=ParameterValidator(),
    )
    plan, _ = agent.build_parameter_plan(
        agent_run_id="AR_poc_test_fallback",
        step_index=1,
        skill_name="envelope_spectrum",
        diagnostic_question="cold start, no band evidence yet",
        signal_ids=["SIG1"],
        usable_segment_ids=["SEG1"],
        signal_repository=_FakeSignalRepo(),
        blackboard_summary=blackboard_summary,
    )
    # 没 evidence 时仍应 unsafe default + requires_human=True (合同对称性)
    band_source = next((src for src in plan.parameter_sources if src.name == "band"), None)
    assert band_source is not None
    assert band_source.source == "default"
    assert plan.requires_human_confirmation is True
