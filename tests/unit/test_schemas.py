from schemas.asset_schema import AssetCreateRequest
from schemas.blackboard_schema import BlackboardState
from schemas.skill_schema import SkillRunRequest


def test_asset_schema() -> None:
    payload = AssetCreateRequest(asset_name="a", gearbox_type="planetary")
    assert payload.asset_name == "a"


def test_skill_request_schema() -> None:
    req = SkillRunRequest(session_id="DS_x", diagnostic_question="q", parameters={"signal_id": "SIG_x"})
    assert req.session_id == "DS_x"


def test_blackboard_schema() -> None:
    b = BlackboardState(session_id="DS", asset_id="A")
    assert b.tool_call_ids == []
