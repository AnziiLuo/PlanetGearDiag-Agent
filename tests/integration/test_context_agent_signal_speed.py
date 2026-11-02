"""验证理论参照优先使用 signal.nominal_speed, asset.gear_config.nominal_speed 仅作 fallback。"""
from __future__ import annotations

from agents.context_agent import ContextAgent
from app.dependencies import get_object_store, get_skill_registry
from core.ids import new_asset_id
from data.ingestion.ingestion_pipeline import ingest_signal_file
from db.repositories.asset_repository import AssetRepository
from db.repositories.signal_repository import SignalRepository
from schemas.asset_schema import AssetCreateRequest
from schemas.gear_schema import GearConfigModel, NominalSpeed
from schemas.session_schema import DiagnosticSessionCreateRequest
from schemas.signal_schema import SignalUploadMeta
from app.api.routes_sessions import start_session


def _seed_asset(db_session, with_speed: bool) -> str:
    """新建一个最小可用的 planetary asset, 可选是否带 nominal_speed."""
    asset_id = new_asset_id()
    gear_config = GearConfigModel(
        sun_teeth=28,
        planet_teeth=36,
        ring_teeth=100,
        planet_count=4,
        fixed_member="ring",
        input_member="sun",
        output_member="carrier",
        nominal_speed=(
            NominalSpeed(member="sun", value=1800.0, unit="rpm") if with_speed else None
        ),
    )
    AssetRepository(db_session).create(
        asset_id,
        AssetCreateRequest(
            asset_name="phase1-shim-test",
            gearbox_type="single_stage_planetary",
            gear_config=gear_config,
            sensors=[],
        ),
    )
    return asset_id


def _upload_signal(db_session, asset_id: str, speed: NominalSpeed | None):
    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset_id,
            sampling_rate_hz=20000.0,
            signal_unit="m/s^2",
            channel_names=["ch1"],
            tachometer_available=False,
            nominal_speed=speed,
        ),
        uploaded_bytes=b"ch1\n0.1\n0.2\n0.3\n0.4\n",
        filename="shim_test.csv",
        store=get_object_store(),
    )
    return SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)


def test_context_agent_uses_signal_speed_without_mutating_asset(db_session):
    """asset 缺 nominal_speed + signal 有 → build_context_reference 成功且不回写 asset."""
    asset_id = _seed_asset(db_session, with_speed=False)
    signal = _upload_signal(
        db_session,
        asset_id,
        speed=NominalSpeed(member="sun", value=600.0, unit="rpm"),
    )
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset_id,
            signal_ids=[signal.signal_id],
            user_goal="phase1 shim test",
        ),
        db=db_session,
    )

    agent = ContextAgent(
        db=db_session,
        registry=get_skill_registry(),
        object_store=get_object_store(),
    )
    out = agent.build_context_reference(
        session_id=session.session_id, signal_id=signal.signal_id
    )
    assert out["reliability"] != "insufficient", out
    assert round(out["mesh_frequency"]["value_hz"], 2) == 218.75

    asset_after = AssetRepository(db_session).get(asset_id)
    assert asset_after is not None
    assert asset_after.gear_config.nominal_speed is None


def test_context_agent_signal_speed_overrides_asset_fallback(db_session):
    """asset 和 signal 都有 nominal_speed → 理论计算用 signal 的采集工况速度."""
    asset_id = _seed_asset(db_session, with_speed=True)  # asset@1800
    signal = _upload_signal(
        db_session,
        asset_id,
        speed=NominalSpeed(member="sun", value=600.0, unit="rpm"),  # signal@600
    )
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset_id,
            signal_ids=[signal.signal_id],
            user_goal="phase1 idempotent test",
        ),
        db=db_session,
    )
    out = ContextAgent(
        db=db_session,
        registry=get_skill_registry(),
        object_store=get_object_store(),
    ).build_context_reference(
        session_id=session.session_id, signal_id=signal.signal_id
    )

    assert round(out["mesh_frequency"]["value_hz"], 2) == 218.75
    asset_after = AssetRepository(db_session).get(asset_id)
    assert asset_after is not None
    assert asset_after.gear_config.nominal_speed is not None
    assert asset_after.gear_config.nominal_speed.value == 1800.0


def test_context_agent_no_backfill_when_signal_lacks_speed(db_session):
    """asset + signal 都没转速 → shim 不抛异常, 也不写脏数据;
    下游 speed_relation_solver 自然报 ValueError (pre-existing pipeline 行为).
    """
    import pytest

    asset_id = _seed_asset(db_session, with_speed=False)
    signal = _upload_signal(db_session, asset_id, speed=None)
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset_id,
            signal_ids=[signal.signal_id],
            user_goal="phase1 no-speed test",
        ),
        db=db_session,
    )
    with pytest.raises(ValueError, match="incomplete gear config"):
        ContextAgent(
            db=db_session,
            registry=get_skill_registry(),
            object_store=get_object_store(),
        ).build_context_reference(
            session_id=session.session_id, signal_id=signal.signal_id
        )

    # 没有 signal 转速可回填, asset.gear_config.nominal_speed 应保持 None
    asset_after = AssetRepository(db_session).get(asset_id)
    assert asset_after is not None
    assert asset_after.gear_config.nominal_speed is None
