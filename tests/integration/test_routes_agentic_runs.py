"""``/api/agentic-runs`` 路由的 integration tests.

设计原则:
- 不调真实 acpx / NotebookLM (太慢, CI 不可控).
- 用 mock provider + monkeypatch 让 ``MockLLMProvider.generate`` 返回有效 ReAct JSON,
  让 controller 真的能跑几步; 默认 mock 返回 13 步格式的 JSON, ``parse_react`` 解析失败,
  controller 会 break, 适合验证 thread 异常处理.
- thread 是 daemon, 测试结束自动收;但断言前用 ``thread.join`` / 轮询等待状态稳定.
"""
from __future__ import annotations

import time
from typing import Any

import pytest

from app.api.routes_agentic_runs import (
    create_agentic_run,
    get_agentic_run,
    get_agentic_run_summary,
    list_agentic_run_messages,
    start_agentic_run,
    stop_agentic_run,
)
from app.api.routes_assets import create_asset
from app.api.routes_sessions import start_session
from app.dependencies import get_object_store, get_skill_registry
from data.ingestion.ingestion_pipeline import ingest_signal_file
from db.repositories.signal_repository import SignalRepository
from schemas.agentic_schema import AgenticRunCreateRequest
from schemas.asset_schema import AssetCreateRequest
from schemas.llm_schema import LLMGenerateResponse
from schemas.session_schema import DiagnosticSessionCreateRequest
from schemas.signal_schema import SignalUploadMeta


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _bootstrap_session(db_session, sample_asset_payload) -> str:
    """新建 asset + signal + session, 返回 session_id."""
    asset = create_asset(AssetCreateRequest(**sample_asset_payload), db=db_session)
    signal_record, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=2048,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="agentic_test",
        ),
        uploaded_bytes=b"ch1\n0.0\n0.1\n0.2\n0.3\n",
        filename="agentic_test.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(
        signal_record, metadata=metadata, preview=preview
    )
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset.asset_id,
            signal_ids=[signal.signal_id],
            user_goal="agentic api test",
        ),
        db=db_session,
    )
    return session.session_id


def _wait_for_status(
    db_session, agent_run_id: str, expected: set[str], timeout_sec: float = 10.0
) -> str:
    """轮询 GET /agentic-runs/{id} 直到 status ∈ expected 或超时.

    返回最后看到的 status (用于诊断). 不抛 — 测试自己断言.
    """
    deadline = time.monotonic() + timeout_sec
    last = ""
    while time.monotonic() < deadline:
        # 用独立 db_session 查 (route 模式), 避免 thread 写后本 session 看不到
        from db.database import SessionLocal

        check_db = SessionLocal()
        try:
            run = get_agentic_run(
                agent_run_id,
                db=check_db,
                registry=get_skill_registry(),
                store=get_object_store(),
            )
            last = run.status
            if last in expected:
                return last
        finally:
            check_db.close()
        time.sleep(0.2)
    return last


def _patch_react_provider(monkeypatch, react_actions: list[dict[str, Any]]) -> None:
    """让 MockLLMProvider 按顺序返回 ReAct JSON, 跑完后返回 finalize.

    actions: list of {"name": "...", "args": {...}}. 用完后所有调用都返 finalize.
    """
    import json

    from llm.providers import mock_provider

    state: dict[str, int] = {"i": 0}

    def fake_generate(self, request):  # noqa: ANN001
        i = state["i"]
        state["i"] = i + 1
        if i < len(react_actions):
            obj = {"thought": f"step {i+1}", "action": react_actions[i]}
        else:
            obj = {
                "thought": "done",
                "action": {
                    "name": "finalize",
                    "args": {
                        "top_hypothesis": "test_hypothesis",
                        "severity": "moderate",
                        "confidence": "low",
                        # F2 判别闸契约: 合成场景 top-2 分差极小, 无判别证据时必须
                        # 明示"当前证据不可判别, 需补测" + confidence ≤ medium 才放行。
                        "reasoning": (
                            "mock test reasoning -- 当前证据不可判别, 需补测 tach/多测点确认; "
                            "should be at least fifty chars to pass the validation check in finalize."
                        ),
                    },
                },
            }
        raw = json.dumps(obj, ensure_ascii=False)
        return LLMGenerateResponse(
            raw_text=raw, usage={"input_tokens": 1, "output_tokens": 1}
        )

    monkeypatch.setattr(mock_provider.MockLLMProvider, "generate", fake_generate)


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------
def test_create_agentic_run_returns_created_status(db_session, sample_asset_payload):
    session_id = _bootstrap_session(db_session, sample_asset_payload)
    run = create_agentic_run(
        AgenticRunCreateRequest(
            session_id=session_id, provider="mock", max_steps=5
        ),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    assert run.agent_run_id.startswith("AGR_")
    assert run.status == "created"
    assert run.run_mode == "agentic_poc"
    assert run.provider == "mock"
    assert run.max_steps == 5
    assert run.allow_human_gate is False
    assert run.current_step_index == 0


def test_create_run_with_unknown_session_returns_404(db_session):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        create_agentic_run(
            AgenticRunCreateRequest(
                session_id="DS_does_not_exist", provider="mock", max_steps=5
            ),
            db=db_session,
            registry=get_skill_registry(),
            store=get_object_store(),
        )
    assert exc.value.status_code == 404


def test_get_unknown_agentic_run_returns_404(db_session):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        get_agentic_run(
            "AGR_does_not_exist",
            db=db_session,
            registry=get_skill_registry(),
            store=get_object_store(),
        )
    assert exc.value.status_code == 404


def test_start_returns_immediately_then_thread_terminates(
    db_session, sample_asset_payload, monkeypatch
):
    """start 应在 1s 内返回 (thread 异步). 用默认 mock provider 返非 ReAct JSON,
    controller 第一步 parse_error 就 break. 等 5s 内 status 应转为 stopped.
    """
    session_id = _bootstrap_session(db_session, sample_asset_payload)
    run = create_agentic_run(
        AgenticRunCreateRequest(session_id=session_id, provider="mock", max_steps=3),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    t0 = time.monotonic()
    started = start_agentic_run(
        run.agent_run_id,
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    elapsed = time.monotonic() - t0
    assert elapsed < 1.0, f"start took {elapsed:.2f}s, expected <1s (should be async)"
    assert started.status == "running"

    # 等 thread 跑完 (mock 返 13 步格式 JSON, parse_react 失败 → 重试一次 → 写
    # parse_error 并 break). 应在几秒内完成.
    final_status = _wait_for_status(
        db_session, run.agent_run_id, {"stopped", "completed"}, timeout_sec=10.0
    )
    assert final_status in {"stopped", "completed"}, f"thread didn't terminate, status={final_status}"


def test_full_react_run_writes_messages_and_finalizes(
    db_session, sample_asset_payload, monkeypatch
):
    """patch mock provider 让它按 ReAct 格式返 list_skills → finalize.
    跑完后:
    - status=completed
    - messages 含 react_list_skills + react_finalize
    - summary.finalized 非空
    """
    # finalize 现在要求 history 里有成功的 generate_report. 这里 stub 让 controller
    # 直接拿 ok 不真跑 report agent (省事 + 不需要 ReportRepository / sections /
    # claims fixture).
    from agents.agentic_controller import AgenticController

    monkeypatch.setattr(
        AgenticController,
        "_tool_generate_report",
        lambda self, args, step_index: {"status": "ok", "report_id": "REPORT_test"},
    )
    _patch_react_provider(
        monkeypatch,
        react_actions=[
            {"name": "list_skills", "args": {}},
            {"name": "read_blackboard", "args": {}},
            {"name": "generate_report", "args": {}},
        ],
        # 之后 fake_generate 自动返 finalize
    )
    session_id = _bootstrap_session(db_session, sample_asset_payload)
    run = create_agentic_run(
        AgenticRunCreateRequest(session_id=session_id, provider="mock", max_steps=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    start_agentic_run(
        run.agent_run_id,
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    final_status = _wait_for_status(
        db_session, run.agent_run_id, {"completed", "stopped"}, timeout_sec=20.0
    )
    assert final_status == "completed", f"expected completed, got {final_status}"

    # 用新 session 拿 messages (跨 thread 写, 当前 db_session cache 不够新)
    from db.database import SessionLocal

    check_db = SessionLocal()
    try:
        msgs_resp = list_agentic_run_messages(
            run.agent_run_id,
            db=check_db,
            registry=get_skill_registry(),
            store=get_object_store(),
        )
        types = {m["message_type"] for m in msgs_resp.messages}
        assert "react_list_skills" in types
        assert "react_read_blackboard" in types
        assert "react_finalize" in types
        assert "finalize" in types

        summary = get_agentic_run_summary(
            run.agent_run_id,
            db=check_db,
            registry=get_skill_registry(),
            store=get_object_store(),
        )
        assert summary.status == "completed"
        assert summary.finalized is not None
        assert summary.finalized.get("top_hypothesis") == "test_hypothesis"
        assert summary.steps_used >= 3  # list_skills + read_blackboard + finalize
    finally:
        check_db.close()


def test_stop_cooperative_cancel_terminates_thread(
    db_session, sample_asset_payload, monkeypatch
):
    """patch mock provider 让它返 read_blackboard 反复无 finalize, 然后 stop,
    controller 应在下一轮主循环顶部检查到 stopped 后 break.
    """
    # 让 LLM 永远返 read_blackboard, 不 finalize, 撑够时间让 stop 命中
    import json

    from llm.providers import mock_provider

    def fake_generate(self, request):  # noqa: ANN001
        return LLMGenerateResponse(
            raw_text=json.dumps(
                {"thought": "x", "action": {"name": "read_blackboard", "args": {}}}
            ),
            usage={"input_tokens": 1, "output_tokens": 1},
        )

    monkeypatch.setattr(mock_provider.MockLLMProvider, "generate", fake_generate)

    session_id = _bootstrap_session(db_session, sample_asset_payload)
    run = create_agentic_run(
        AgenticRunCreateRequest(session_id=session_id, provider="mock", max_steps=20),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    start_agentic_run(
        run.agent_run_id,
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )

    # 让 controller 跑 1-2 步 (每步含 sleep(3))
    time.sleep(2.0)

    # cooperative stop
    stopped = stop_agentic_run(
        run.agent_run_id,
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    assert stopped.status == "stopped"

    # 等 controller 在下一轮 (sleep(3) 后再查) break
    final_status = _wait_for_status(
        db_session, run.agent_run_id, {"stopped"}, timeout_sec=15.0
    )
    assert final_status == "stopped"

    # 不应该跑满 20 步
    from db.database import SessionLocal

    check_db = SessionLocal()
    try:
        run_after = get_agentic_run(
            run.agent_run_id,
            db=check_db,
            registry=get_skill_registry(),
            store=get_object_store(),
        )
        assert run_after.current_step_index < 20
    finally:
        check_db.close()


def test_stop_idempotent(db_session, sample_asset_payload):
    """连续 stop 同一 run 不报错."""
    session_id = _bootstrap_session(db_session, sample_asset_payload)
    run = create_agentic_run(
        AgenticRunCreateRequest(session_id=session_id, provider="mock", max_steps=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    out1 = stop_agentic_run(
        run.agent_run_id,
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    out2 = stop_agentic_run(
        run.agent_run_id,
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    assert out1.status == "stopped"
    assert out2.status == "stopped"
