"""Phase 4 集成测试: 验证 _tool_finalize 在 LLM top != 规则 top 时返回 warning + ranking_mismatch=true,
    且不阻塞 finalize.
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
    # mismatch / 审计逻辑, 不走完整 ReAct 主循环, 所以 seed 一条 fake history.
    controller.history.append({
        "step_index": 0,
        "action": {"name": "generate_report", "args": {}},
        "observation": {"status": "ok", "report_id": "REPORT_test"},
    })
    return controller


def _seed_session_with_top(db_session, top_name: str, top_score: float):
    """创建 session + 12 个初始假设, 把指定 name 设为最高分."""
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
    found = False
    for state in states:
        if state.name == top_name:
            state.current_score = top_score
            found = True
        else:
            # 分差 0.2 > 0.15: 本文件测 mismatch/审计路径, 不测 F2 判别闸
            # (top-2 分差 <0.15 会被判别闸 precondition_failed 退回, 那是另一个契约)。
            state.current_score = max(0.0, top_score - 0.2)
        # These tests exercise post-finalize auditing, after member discrimination.
        if state.name in {"planet_gear_local_fault", "sun_gear_local_fault"}:
            state.score_breakdown["member_discrimination"] = "present"
        repo.upsert(state)
    assert found, f"top_name '{top_name}' not in catalog"
    return session_id


def test_finalize_no_mismatch_when_llm_picks_rule_top(db_session):
    """LLM 选的 top 等于规则 top 时, observation 不带 warning, ranking_mismatch=false."""
    session_id = _seed_session_with_top(db_session, "planet_gear_local_fault", 0.50)
    controller = _make_controller(db_session, session_id)

    args = {
        "top_hypothesis": "planet_gear_local_fault",
        "severity": "moderate",
        "confidence": "medium",
        "reasoning": "x" * 60,  # >= 50 chars
    }
    result = controller._tool_finalize(args, step_index=10)

    assert result["status"] == "ok"
    assert result["ranking_mismatch"] is False
    assert result["rule_top_name"] == "planet_gear_local_fault"
    assert "warning" not in result
    assert isinstance(result["rule_top_3"], list) and len(result["rule_top_3"]) <= 3


def test_finalize_warns_on_mismatch(db_session):
    """LLM 选 sun_gear (规则 top 是 planet_gear) 时, observation 含 warning + ranking_mismatch=true."""
    session_id = _seed_session_with_top(db_session, "planet_gear_local_fault", 0.50)
    controller = _make_controller(db_session, session_id)

    args = {
        "top_hypothesis": "sun_gear_local_fault",
        "severity": "moderate",
        "confidence": "medium",
        "reasoning": "I think it's sun gear despite the rule ranking, based on RAG evidence.",
    }
    result = controller._tool_finalize(args, step_index=10)

    # 不阻塞: 仍 status=ok
    assert result["status"] == "ok"
    assert result["ranking_mismatch"] is True
    assert result["rule_top_name"] == "planet_gear_local_fault"
    assert result["top_hypothesis"] == "sun_gear_local_fault"
    assert "warning" in result
    assert "planet_gear_local_fault" in result["warning"]
    assert "sun_gear_local_fault" in result["warning"]
    assert isinstance(result["rule_top_3"], list)


def test_finalize_validation_errors_unchanged(db_session):
    """已有 validation 路径不被破坏."""
    session_id = _seed_session_with_top(db_session, "planet_gear_local_fault", 0.50)
    controller = _make_controller(db_session, session_id)

    # 缺 top
    bad = controller._tool_finalize({"confidence": "medium", "reasoning": "x" * 60}, step_index=1)
    assert bad["status"] == "validation_error"

    # 非法 confidence
    bad = controller._tool_finalize(
        {"top_hypothesis": "planet_gear_local_fault", "confidence": "very_high",
         "reasoning": "x" * 60},
        step_index=1,
    )
    assert bad["status"] == "validation_error"

    # reasoning 太短
    bad = controller._tool_finalize(
        {"top_hypothesis": "planet_gear_local_fault", "confidence": "medium",
         "reasoning": "short"},
        step_index=1,
    )
    assert bad["status"] == "validation_error"


def test_finalize_persists_finalized_with_audit_fields(db_session):
    """controller.finalized 必须含 ranking_mismatch / rule_top_3 / rule_top_name 三个新字段, 供 summary / 后续审计读."""
    session_id = _seed_session_with_top(db_session, "planet_gear_local_fault", 0.50)
    controller = _make_controller(db_session, session_id)

    args = {
        "top_hypothesis": "sun_gear_local_fault",
        "severity": "moderate",
        "confidence": "low",
        "reasoning": "x" * 60,
    }
    controller._tool_finalize(args, step_index=12)

    assert controller.finalized is not None
    assert "ranking_mismatch" in controller.finalized
    assert "rule_top_3" in controller.finalized
    assert "rule_top_name" in controller.finalized
    assert controller.finalized["ranking_mismatch"] is True
