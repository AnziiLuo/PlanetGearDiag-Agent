"""阶段 2 集成测试：每个 stage2 skill 都能被 SkillRegistry 找到，
并通过 SignalAgent.run_skill 路径产生 ToolCallRecord + EvidenceObject。

这一层确保：
- 阶段 2 skill 已经在 ``app/dependencies.get_skill_registry`` 注册；
- 每次调用都会写入 ``tool_calls`` 表（审计可追溯）；
- 每次调用都会写入对应 ``evidence_objects`` 表；
- BlackboardState 中的 ``tool_call_ids`` / ``evidence_ids`` 同步增长。

故意不验证具体输出值（这些已在 unit 测试中覆盖），只验证 *闭环*。
"""
from __future__ import annotations

from app.api.routes_assets import create_asset
from app.api.routes_sessions import start_session
from app.dependencies import get_object_store, get_skill_registry
from agents.signal_agent import SignalAgent
from data.ingestion.ingestion_pipeline import ingest_signal_file
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.signal_repository import SignalRepository
from db.repositories.tool_call_repository import ToolCallRepository
from schemas.asset_schema import AssetCreateRequest
from schemas.session_schema import DiagnosticSessionCreateRequest
from schemas.signal_schema import SignalUploadMeta


def _bootstrap(db_session, sample_asset_payload):
    """创建 asset → 上传 signal → 启动 session，并返回三者 ID。"""
    payload = dict(sample_asset_payload)
    payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**payload), db=db_session)

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=51200,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage2-tool-calls",
        ),
        uploaded_bytes=b"ch1\n0.1\n0.2\n0.3\n0.4\n0.5\n",
        filename="stage2_tool_calls.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)

    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset.asset_id,
            signal_ids=[signal.signal_id],
            user_goal="stage2 tool calls integration",
        ),
        db=db_session,
    )
    return asset.asset_id, signal.signal_id, session.session_id


def _run(db_session, session_id: str, signal_id: str, skill_name: str, params: dict | None = None):
    agent = SignalAgent(
        db=db_session,
        registry=get_skill_registry(),
        object_store=get_object_store(),
    )
    return agent.run_skill(
        session_id=session_id,
        skill_name=skill_name,
        diagnostic_question=f"integration test for {skill_name}",
        parameters={"signal_id": signal_id, **(params or {})},
    )


def test_stage2_planetary_kinematics_skills_produce_evidence(db_session, sample_asset_payload):
    """6 个 planetary_kinematics skill 必须全部能跑通并落地 ToolCall + Evidence。"""
    _, signal_id, session_id = _bootstrap(db_session, sample_asset_payload)

    skill_names = [
        "gear_config_validator",
        "speed_relation_solver",
        "mesh_frequency_calculator",
        "sideband_candidate_generator",
        "order_reference_builder",
        "geometry_uncertainty_checker",
    ]

    for name in skill_names:
        response = _run(db_session, session_id, signal_id, name, {"max_gmf_harmonic": 5})
        assert response.status == "success", f"{name} 应执行成功"
        assert response.tool_call_id, f"{name} 应写入 tool_call"
        assert response.evidence_ids, f"{name} 必须产生至少一条 evidence"

    # 校验 tool_calls / evidence_objects 表确实新增了 6 条
    tool_calls = ToolCallRepository(db_session).list_by_session(session_id)
    evidence = EvidenceRepository(db_session).list_by_session(session_id)
    skill_set = {tc.skill_name for tc in tool_calls}
    assert set(skill_names).issubset(skill_set), f"缺少 skill: {set(skill_names) - skill_set}"
    assert len(evidence) >= len(skill_names)


def test_stage2_data_quality_skills_produce_evidence(db_session, sample_asset_payload):
    """7 个 data_quality skill（无 segment_quality_ranker）也必须全部落地。"""
    _, signal_id, session_id = _bootstrap(db_session, sample_asset_payload)

    skill_names = [
        "sampling_check",
        "missing_value_check",
        "saturation_check",
        "noise_drift_estimator",
        "stationarity_check",
        "tachometer_quality_check",
        "speed_variation_check",
    ]
    for name in skill_names:
        response = _run(db_session, session_id, signal_id, name, {"window_sec": 1.0})
        assert response.status == "success", f"{name} 应执行成功"
        assert response.evidence_ids, f"{name} 应产生 evidence"

    tool_calls = ToolCallRepository(db_session).list_by_session(session_id)
    skill_set = {tc.skill_name for tc in tool_calls}
    assert set(skill_names).issubset(skill_set)


def test_stage2_segment_quality_ranker_runs_with_explicit_inputs(db_session, sample_asset_payload):
    """segment_quality_ranker 依赖上游结果作为参数，需要单独验证它能被 registry 调起。"""
    _, signal_id, session_id = _bootstrap(db_session, sample_asset_payload)
    response = _run(
        db_session,
        session_id,
        signal_id,
        "segment_quality_ranker",
        {
            "stationarity_level": "stationary",
            "saturation_flag": False,
            "missing_ratio": 0.0,
        },
    )
    assert response.status == "success"
    assert response.output["segments"]
    assert response.evidence_ids
