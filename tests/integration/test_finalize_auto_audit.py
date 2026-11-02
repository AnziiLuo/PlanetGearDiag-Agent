"""Phase v2-A 集成测试: 验证 _tool_finalize 内置自动审计 + 幻觉检测.

3 个场景:
1. LLM reasoning 引用 'assess_confidence ... score 0.99', 但 session 内 0 次调过
   → hallucinated_tool_use=True, numerical_hallucination=True
2. LLM reasoning 不引用任何工具, 仅描述证据
   → hallucination flags 全 False
3. LLM reasoning 引用 score 与真值差仅 0.05 (低于阈值 0.10)
   → numerical_hallucination=False (容许小偏差)

同时验证:
- finalized.auto_critic 非空 (含 contradiction_count / alternative_cause_names 等)
- finalized.auto_assess_confidence 非空 (rule_calibrated_confidence ∈ {high,medium,low})
"""
from __future__ import annotations

from agents.agentic_controller import AgenticController
from app.dependencies import get_object_store, get_skill_registry
from core.ids import new_agent_run_id, new_session_id
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.session_repository import SessionRepository
from reasoning.hypothesis_initializer import build_initial_states


def _make_controller(db_session, session_id: str) -> AgenticController:
    controller = AgenticController(
        db=db_session,
        registry=get_skill_registry(),
        object_store=get_object_store(),
        agent_run_id=new_agent_run_id(),
        session_id=session_id,
        user_goal="test goal",
        max_steps=5,
        provider_name="mock",
        log_path=None,
        persist_raw=False,
    )
    # 满足 _tool_finalize 的 generate_report 先决条件. 这里直接测 finalize 的
    # auto_critic / assess / 幻觉检测, 不走完整 ReAct 主循环, 所以 seed fake history.
    controller.history.append({
        "step_index": 0,
        "action": {"name": "generate_report", "args": {}},
        "observation": {"status": "ok", "report_id": "REPORT_test"},
    })
    return controller


def _seed(db_session, top_name: str, top_score: float):
    session_id = new_session_id()
    SessionRepository(db_session).create(
        session_id=session_id, asset_id="ASSET_TEST",
        signal_ids=[], user_goal="test", blackboard_initialized=False,
    )
    repo = HypothesisRepository(db_session)
    states = build_initial_states(session_id)
    for state in states:
        if state.name == top_name:
            state.current_score = top_score
        else:
            # 分差 0.2 > 0.15: 本文件测 auto-audit/幻觉检测, 不测 F2 判别闸
            # (0.15 边界会被 SQLite round-trip 浮点误差随机触发)。
            state.current_score = max(0.0, top_score - 0.2)
        # These tests exercise post-finalize auditing, after member discrimination.
        if state.name in {"planet_gear_local_fault", "sun_gear_local_fault"}:
            state.score_breakdown["member_discrimination"] = "present"
        repo.upsert(state)
    return session_id


def test_finalize_runs_auto_critic_and_assess(db_session):
    """finalize 内部应自动跑 critic 与 calibrate_confidence, 把结果落 finalized dict."""
    session_id = _seed(db_session, "planet_gear_local_fault", 0.50)
    controller = _make_controller(db_session, session_id)

    args = {
        "top_hypothesis": "planet_gear_local_fault",
        "severity": "moderate",
        "confidence": "medium",
        "reasoning": "x" * 80,
    }
    result = controller._tool_finalize(args, step_index=10)

    assert result["status"] == "ok"
    # auto_critic 字段必须存在且非空
    assert "auto_critic" in result
    auto_critic = result["auto_critic"]
    assert auto_critic is not None and "error" not in auto_critic
    assert "summary" in auto_critic
    assert "contradiction_count" in auto_critic
    assert isinstance(auto_critic.get("alternative_cause_names"), list)
    # auto_assess_confidence 必须含 rule_calibrated_confidence
    assert "auto_assess_confidence" in result
    auto_assess = result["auto_assess_confidence"]
    assert auto_assess is not None and "error" not in auto_assess
    assert auto_assess["rule_calibrated_confidence"] in {"high", "medium", "low"}
    assert auto_assess["score"] == 0.5


def test_finalize_detects_hallucinated_tool_use(db_session):
    """LLM reasoning 假装用过 assess_confidence (实际 0 次), 应被检测."""
    session_id = _seed(db_session, "planet_gear_local_fault", 0.40)
    controller = _make_controller(db_session, session_id)

    # reasoning 引用 assess_confidence 但 history 是空的 (没调过任何工具)
    fake_reasoning = (
        "通过 assess_confidence 规则给 medium (score 0.99, 5独立支持域, 0反证). "
        "结合包络谱证据, 综合判断为 planet 局部故障."
    )
    args = {
        "top_hypothesis": "planet_gear_local_fault",
        "severity": "moderate",
        "confidence": "medium",
        "reasoning": fake_reasoning,
    }
    result = controller._tool_finalize(args, step_index=15)

    assert result["status"] == "ok"
    assert result["hallucinated_tool_use"] is True, (
        f"应检测到 assess_confidence 假装调用; details={result.get('hallucination_details')}"
    )
    assert result["numerical_hallucination"] is True, (
        f"score 0.99 vs 真值 0.4 应触发数值幻觉; details={result.get('hallucination_details')}"
    )
    details = result["hallucination_details"]
    assert any("assess_confidence" in d for d in details)
    assert any("score=0.99" in d for d in details)
    # warning 字段必须含幻觉提示
    assert "warning" in result
    assert "幻觉" in result["warning"]


def test_finalize_no_hallucination_when_reasoning_clean(db_session):
    """reasoning 仅描述证据, 不引用任何工具或可疑数字, flags 应全 False."""
    session_id = _seed(db_session, "planet_gear_local_fault", 0.45)
    controller = _make_controller(db_session, session_id)

    clean_reasoning = (
        "包络谱在 GMF 附近呈现明显 carrier-spaced sidebands (间距 2.43Hz=carrier), "
        "结合 fast_kurtogram 选定的 468.75-546.88Hz 解调带, 综合判断为 planet 局部故障."
    )
    args = {
        "top_hypothesis": "planet_gear_local_fault",
        "severity": "moderate",
        "confidence": "medium",
        "reasoning": clean_reasoning,
    }
    result = controller._tool_finalize(args, step_index=12)

    assert result["status"] == "ok"
    assert result["hallucinated_tool_use"] is False
    assert result["numerical_hallucination"] is False
    assert result["hallucination_details"] == []


def test_finalize_score_within_threshold_not_flagged(db_session):
    """reasoning 引用 score 与真值差 ≤0.10 不算幻觉."""
    session_id = _seed(db_session, "planet_gear_local_fault", 0.50)
    controller = _make_controller(db_session, session_id)

    # 真值 0.50; LLM 写 0.55 (差 0.05, 在阈值 0.10 内)
    near_correct = (
        "包络谱评分约 score 0.55, 综合证据判断为 planet 局部故障." + "x" * 30
    )
    args = {
        "top_hypothesis": "planet_gear_local_fault",
        "severity": "moderate",
        "confidence": "medium",
        "reasoning": near_correct,
    }
    result = controller._tool_finalize(args, step_index=12)

    assert result["status"] == "ok"
    assert result["numerical_hallucination"] is False, (
        f"差 0.05 不应触发数值幻觉; details={result.get('hallucination_details')}"
    )


def test_finalize_freq_numbers_not_misclassified_as_score(db_session):
    """reasoning 里 'f=257 Hz' 这种频率值不该被误判成 hypothesis score."""
    session_id = _seed(db_session, "planet_gear_local_fault", 0.50)
    controller = _make_controller(db_session, session_id)

    reasoning_with_freq = (
        "包络谱在 GMF f=257.43 Hz 附近呈现 264.97 Hz 的 carrier-spaced sidebands, "
        "频带选定 468.75-546.88 Hz, 综合判断为 planet 局部故障."
    )
    args = {
        "top_hypothesis": "planet_gear_local_fault",
        "severity": "moderate",
        "confidence": "medium",
        "reasoning": reasoning_with_freq,
    }
    result = controller._tool_finalize(args, step_index=12)

    assert result["status"] == "ok"
    assert result["numerical_hallucination"] is False, (
        "频率数字不应被当作 hypothesis score 触发幻觉; "
        f"details={result.get('hallucination_details')}"
    )
