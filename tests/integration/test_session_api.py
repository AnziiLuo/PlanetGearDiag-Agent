from app.api.routes_sessions import start_session
from core.ids import new_asset_id, new_signal_id
from db.repositories.asset_repository import AssetRepository
from db.repositories.signal_repository import SignalRepository
from schemas.asset_schema import AssetCreateRequest
from schemas.session_schema import DiagnosticSessionCreateRequest
from schemas.signal_schema import SignalRecord


def test_start_session(db_session, sample_asset_payload):
    asset = AssetRepository(db_session).create(new_asset_id(), AssetCreateRequest(**sample_asset_payload))
    signal = SignalRecord(
        signal_id=new_signal_id(),
        asset_id=asset.asset_id,
        file_uri="local://signals/x.csv",
        sampling_rate_hz=1000,
        signal_unit="g",
        channel_count=1,
        duration_sec=1.0,
        file_format="csv",
        channel_names=["CH1"],
        tachometer_available=False,
    )
    SignalRepository(db_session).create(signal, metadata={}, preview={"sample_count": 1000, "channel_count": 1, "duration_sec": 1.0, "file_format": "csv"})

    out = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset.asset_id,
            signal_ids=[signal.signal_id],
            user_goal="检查该信号是否可以进入后续行星齿轮故障诊断。",
        ),
        db=db_session,
    )
    assert out.session_id.startswith("DS_")
    assert out.blackboard_initialized is True
