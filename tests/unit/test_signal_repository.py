"""Phase 1 nominal_speed 迁移: 验证 SignalRepository round-trip nominal_speed 经 metadata_json."""
from __future__ import annotations

from core.ids import new_asset_id, new_signal_id
from db.repositories.asset_repository import AssetRepository
from db.repositories.signal_repository import SignalRepository
from schemas.asset_schema import AssetCreateRequest
from schemas.gear_schema import GearConfigModel, NominalSpeed
from schemas.signal_schema import SignalRecord


def _make_asset(db_session) -> str:
    asset_id = new_asset_id()
    AssetRepository(db_session).create(
        asset_id,
        AssetCreateRequest(
            asset_name="test-rig",
            gearbox_type="single_stage_planetary",
            gear_config=GearConfigModel(),
            sensors=[],
        ),
    )
    return asset_id


def _make_signal_record(asset_id: str, speed: NominalSpeed | None) -> SignalRecord:
    return SignalRecord(
        signal_id=new_signal_id(),
        asset_id=asset_id,
        file_uri="local://fake.csv",
        sampling_rate_hz=20000.0,
        signal_unit="m/s^2",
        channel_count=1,
        duration_sec=10.0,
        file_format="csv",
        channel_names=["ch1"],
        tachometer_available=False,
        description=None,
        nominal_speed=speed,
    )


def test_signal_repository_round_trips_nominal_speed(db_session):
    """create 时附带 nominal_speed, get 回来字段一致."""
    asset_id = _make_asset(db_session)
    repo = SignalRepository(db_session)
    speed = NominalSpeed(member="sun", value=600.0, unit="rpm")
    payload = _make_signal_record(asset_id, speed)

    repo.create(payload, metadata={"source": "test"}, preview={"channel_count": 1, "duration_sec": 10})

    fetched = repo.get(payload.signal_id)
    assert fetched is not None
    assert fetched.nominal_speed is not None
    assert fetched.nominal_speed.member == "sun"
    assert fetched.nominal_speed.value == 600.0
    assert fetched.nominal_speed.unit == "rpm"


def test_signal_repository_handles_missing_nominal_speed(db_session):
    """老数据无 nominal_speed 字段, 读出来 nominal_speed=None 不抛异常."""
    asset_id = _make_asset(db_session)
    repo = SignalRepository(db_session)
    payload = _make_signal_record(asset_id, None)
    repo.create(payload, metadata={"source": "legacy"}, preview={"channel_count": 1, "duration_sec": 10})

    fetched = repo.get(payload.signal_id)
    assert fetched is not None
    assert fetched.nominal_speed is None
