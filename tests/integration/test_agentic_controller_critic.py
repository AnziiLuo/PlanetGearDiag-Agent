"""Phase 3 集成测试: 验证 agentic_controller 的 run_critic 与 assess_confidence 工具.

不跑真实 LLM (provider_name='mock'), 不调 NotebookLM. 只直接调 _tool_run_critic /
_tool_assess_confidence, 验证返回结构和与 deterministic 模块的接口契约.
"""
from __future__ import annotations

from agents.agentic_controller import AgenticController
from app.dependencies import get_object_store, get_skill_registry
from core.ids import new_agent_run_id, new_session_id
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.session_repository import SessionRepository
from reasoning.hypothesis_initializer import build_initial_states


def _make_controller(db_session, session_id: str) -> AgenticController:
    return AgenticController(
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


def test_run_critic_returns_structured_record(db_session):
    """run_critic 应返回 contradictions/alternative_causes/overclaim_warnings 字段, status=ok."""
    session_id = new_session_id()
    SessionRepository(db_session).create(
        session_id=session_id,
        asset_id="ASSET_TEST",
        signal_ids=[],
        user_goal="test",
        blackboard_initialized=False,
    )
    # Seed hypotheses 让 critic 有东西审
    repo = HypothesisRepository(db_session)
    states = build_initial_states(session_id)
    for state in states:
        repo.upsert(state)

    controller = _make_controller(db_session, session_id)
    result = controller._tool_run_critic({}, step_index=1)

    assert result["status"] == "ok", f"unexpected status: {result}"
    assert "summary" in result
    assert isinstance(result["contradictions"], list)
    assert isinstance(result["alternative_causes"], list)
    assert isinstance(result["overclaim_warnings"], list)
    assert isinstance(result["missing_context_warnings"], list)
    assert "hint" in result


def test_assess_confidence_returns_calibrated_label(db_session):
    """assess_confidence 在没有 hypothesis_name 时取 top, 返回 rule_calibrated_confidence ∈ {high,medium,low}."""
    session_id = new_session_id()
    SessionRepository(db_session).create(
        session_id=session_id,
        asset_id="ASSET_TEST",
        signal_ids=[],
        user_goal="test",
        blackboard_initialized=False,
    )
    repo = HypothesisRepository(db_session)
    states = build_initial_states(session_id)
    # 把第一个假设手动调高分, 使它成为 top
    states[0].current_score = 0.55
    for state in states:
        repo.upsert(state)

    controller = _make_controller(db_session, session_id)
    result = controller._tool_assess_confidence({}, step_index=1)

    assert result["status"] == "ok", f"unexpected status: {result}"
    assert result["hypothesis"] == states[0].name
    assert result["rule_calibrated_confidence"] in {"high", "medium", "low"}
    assert "support_domain_count" in result
    assert "contradiction_count" in result
    assert "support_evidence_types" in result


def test_assess_confidence_unknown_hypothesis_returns_validation_error(db_session):
    """指定不存在的 hypothesis_name 时, 返回 validation_error 且 available 字段提示可选项."""
    session_id = new_session_id()
    SessionRepository(db_session).create(
        session_id=session_id,
        asset_id="ASSET_TEST",
        signal_ids=[],
        user_goal="test",
        blackboard_initialized=False,
    )
    repo = HypothesisRepository(db_session)
    for state in build_initial_states(session_id):
        repo.upsert(state)

    controller = _make_controller(db_session, session_id)
    result = controller._tool_assess_confidence(
        {"hypothesis_name": "nonexistent_fault"}, step_index=1
    )
    assert result["status"] == "validation_error"
    assert "available" in result
    assert isinstance(result["available"], list)
    assert len(result["available"]) > 0


def test_assess_confidence_empty_session_returns_error(db_session):
    """无 hypothesis 的 session 应返回 validation_error 而不是 crash."""
    session_id = new_session_id()
    SessionRepository(db_session).create(
        session_id=session_id,
        asset_id="ASSET_TEST",
        signal_ids=[],
        user_goal="test",
        blackboard_initialized=False,
    )
    controller = _make_controller(db_session, session_id)
    result = controller._tool_assess_confidence({}, step_index=1)
    assert result["status"] == "validation_error"


def test_dispatch_routes_new_actions(db_session):
    """_dispatch 必须能识别 run_critic / assess_confidence."""
    session_id = new_session_id()
    SessionRepository(db_session).create(
        session_id=session_id,
        asset_id="ASSET_TEST",
        signal_ids=[],
        user_goal="test",
        blackboard_initialized=False,
    )
    for state in build_initial_states(session_id):
        HypothesisRepository(db_session).upsert(state)

    controller = _make_controller(db_session, session_id)
    # run_critic
    out_critic = controller._dispatch("run_critic", {}, step_index=1)
    assert out_critic["status"] == "ok"
    # assess_confidence
    out_conf = controller._dispatch("assess_confidence", {}, step_index=2)
    assert out_conf["status"] == "ok"
    # 未知 action 仍返 unknown_action
    out_unknown = controller._dispatch("not_a_tool", {}, step_index=3)
    assert out_unknown["status"] == "unknown_action"
