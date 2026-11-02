from __future__ import annotations

from agents.agentic_controller import (
    _reasoning_contract,
    _tool_call_decision_summary,
    normalize_reasoning_detail,
    parse_react,
)


def test_parse_react_preserves_public_thought():
    parsed = parse_react(
        '{"thought":"现有证据不足，先读取黑板确认状态。","action":{"name":"read_blackboard","args":{}}}'
    )
    assert parsed["thought"] == "现有证据不足，先读取黑板确认状态。"


def test_parse_react_maps_decision_summary_alias():
    parsed = parse_react(
        '{"decision_summary":"需要核对包络谱峰与理论频率。","action":{"name":"call_skill","args":{"name":"envelope_spectrum"}}}'
    )
    assert parsed["thought"] == "需要核对包络谱峰与理论频率。"


def test_parse_react_keeps_legacy_action_only_compatible():
    parsed = parse_react('{"action":{"name":"read_blackboard","args":{}}}')
    assert parsed["thought"] == ""


def test_detailed_contract_requests_auditable_sections_not_private_chain():
    contract = _reasoning_contract("detailed")
    assert "【当前观察】" in contract
    assert "【候选解释与权衡】" in contract
    assert "隐藏思维链" in contract
    assert normalize_reasoning_detail("DETAILED") == "detailed"


def test_tool_call_without_public_text_gets_non_empty_fallback():
    summary = _tool_call_decision_summary(
        raw_text="",
        action={"name": "call_skill", "args": {"name": "welch_psd"}},
        detail="detailed",
        max_chars=2400,
    )
    assert "call_skill" in summary
    assert "没有附带公开分析摘要" in summary
