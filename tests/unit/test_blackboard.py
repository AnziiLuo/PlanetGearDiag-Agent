from blackboard.blackboard import build_initial_blackboard


def test_blackboard_init() -> None:
    b = build_initial_blackboard("DS1", "A1", ["S1"], "goal")
    assert b.session_id == "DS1"
    assert b.tool_call_ids == []
