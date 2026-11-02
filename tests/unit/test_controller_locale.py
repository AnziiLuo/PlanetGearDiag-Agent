from copy import deepcopy
from string import Formatter
import re

import pytest

from agents.controller_locale import EXACT, TEMPLATES, controller_payload, controller_text


@pytest.mark.parametrize("source,target", TEMPLATES)
def test_controller_templates_preserve_inserted_values(source, target):
    fields = {name for _, name, _, _ in Formatter().parse(source) if name}
    values = {name: f"EV_{name}_123_0.45" for name in fields}
    original = source.format(**values)
    translated = controller_text(original, "en")
    assert translated == target.format(**values)
    assert not re.search(r"[\u4e00-\u9fff]", translated)
    for value in values.values():
        assert value in translated
    assert controller_text(original, "zh") == original


def test_exact_messages_are_english():
    for source, target in EXACT.items():
        assert controller_text(source, "en") == target
        assert not re.search(r"[\u4e00-\u9fff]", target)


def test_compound_audit_warning_keeps_numbers_and_tool_ids():
    source = (
        "检测到 reasoning 中存在可能的工具/数值幻觉: "
        "reasoning 引用了 run_critic 但本 session 内 0 次调用; "
        "reasoning 引用 score=0.95, 但真值=0.45 (偏差 0.50 超阈值 0.10)"
        ". 已记录但不阻塞 finalize. 已用步数 12/40."
    )
    result = controller_text(source, "en")
    assert not re.search(r"[\u4e00-\u9fff]", result)
    for value in ("run_critic", "0.95", "0.45", "0.50", "0.10", "12/40"):
        assert value in result


def test_payload_preserves_original_model_and_external_error_text():
    original = {
        "reasoning": "reasoning 引用了 run_critic 但本 session 内 0 次调用",
        "thought": "原始分析", "answer_text": "原始文献", "error": "外部服务原始错误：连接断开",
        "evidence_ids": ["EV_123"], "score": 0.45,
        "hallucination_details": ["reasoning 引用了 run_critic 但本 session 内 0 次调用"],
        "followup_actions": ["采集升降速工况段做阶次域交叉验证"],
    }
    saved = deepcopy(original)
    translated = controller_payload(original, "en")
    assert original == saved
    for key in ("reasoning", "thought", "answer_text", "error", "evidence_ids", "score"):
        assert translated[key] == original[key]
    assert "run_critic" in translated["hallucination_details"][0]
    assert not re.search(r"[\u4e00-\u9fff]", translated["followup_actions"][0])
