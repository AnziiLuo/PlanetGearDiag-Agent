from app.api.routes_sessions import start_session
from app.api.routes_tools import run_tool
from app.dependencies import get_object_store, get_skill_registry
from core.ids import new_asset_id, new_signal_id
from db.repositories.asset_repository import AssetRepository
from db.repositories.signal_repository import SignalRepository
from schemas.asset_schema import AssetCreateRequest
from schemas.session_schema import DiagnosticSessionCreateRequest
from schemas.signal_schema import SignalRecord
from schemas.skill_schema import SkillRunRequest


def test_tool_call_and_trace(db_session, sample_asset_payload):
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

    session = start_session(
        DiagnosticSessionCreateRequest(asset_id=asset.asset_id, signal_ids=[signal.signal_id], user_goal="check"),
        db=db_session,
    )

    out = run_tool(
        skill_name="signal_profile",
        payload=SkillRunRequest(
            session_id=session.session_id,
            diagnostic_question="该信号文件是否具备基本可读性和元数据完整性？",
            parameters={"signal_id": signal.signal_id},
        ),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )

    assert out.tool_call_id.startswith("TC_")
    assert len(out.evidence_ids) == 1
