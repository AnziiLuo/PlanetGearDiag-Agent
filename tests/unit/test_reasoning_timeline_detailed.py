"""报告详细思路 (react_* thought) 时间线单测.

覆盖 报告详细思路修改方案.md 的 M1/M2/M4:
- 有 react_* 消息: 决策节点摘要 claim (react_ 主干 + 同 step finding/hyp/finalize 合并)
  + section 分层渲染 (决策摘要时间线 / 完整专家分析记录 <details>);
- 无 react_* 消息: 旧路径 (finding/hypothesis_update/finalize 简略 claim);
- detailed thought 无【小标题】时的截断 fallback;
- 证据引用裸写 EV_xxx (不触发 figure_inliner 的 [EV_xxx] 插图锚);
- DOCX 剥离 <details>/<summary> 标签.
"""
from __future__ import annotations

import json

import pytest

from report._reasoning_utils import summarize_thought
from report.docx_renderer import _strip_details_markup
from report.report_claim_builder import ReportClaimBuilder
from report.report_section_builder import ReportSectionBuilder

DETAILED_THOUGHT = (
    "【当前观察】包络谱在 15.14 Hz 出现主峰, 见 [EV_abc123]。"
    "【证据与不确定性】峰值归属仍有两个候选。"
    "【动作理由】需要验证侧带对称性以区分载架调制与局部故障。"
    "【预期验证】违规能量比显著则支持局部故障。"
)


def _msg(step: int, mtype: str, payload: dict) -> dict:
    return {
        "step_index": step,
        "message_type": mtype,
        "content": json.dumps(payload, ensure_ascii=False),
    }


@pytest.fixture
def react_context() -> dict:
    msgs = [
        _msg(1, "react_call_skill", {
            "thought": DETAILED_THOUGHT,
            "action": {"name": "call_skill", "args": {"name": "sideband_rule_checker"}},
            "observation_status": "success",
        }),
        _msg(1, "finding", {
            "text": "违规能量比 0.71, 见 [EV_abc123]",
            "evidence_ids": ["EV_abc123"],
        }),
        _msg(2, "react_update_hypothesis", {
            "thought": "短 thought 无小标题",
            "action": {"name": "update_hypothesis", "args": {}},
            "observation_status": "ok",
        }),
        _msg(2, "hypothesis_update", {
            "name": "planet_gear_local_fault",
            "delta": 0.16,
            "reason": "边带不对称削弱良性调制解释",
            "evidence_ids": ["EV_def456"],
        }),
        _msg(3, "react_finalize", {
            "thought": "证据充分, 收敛",
            "action": {"name": "finalize", "args": {}},
            "observation_status": "ok",
        }),
        _msg(3, "finalize", {
            "top_hypothesis": "planet_gear_local_fault",
            "severity": "medium",
            "confidence": "medium",
            "reasoning": "多方互证",
            "supporting_evidence_ids": ["EV_abc123"],
        }),
    ]
    by_type: dict[str, list[dict]] = {}
    for m in msgs:
        by_type.setdefault(m["message_type"], []).append(m)
    return {"reasoning_messages_by_type": by_type}


def test_decision_nodes_merge_finding_hypothesis_finalize(react_context):
    claims = ReportClaimBuilder().build_reasoning_timeline_claims("R", "S", react_context)
    assert len(claims) == 3

    step1 = next(c for c in claims if c.claim_text.startswith("[step 1]"))
    assert "call_skill(sideband_rule_checker)" in step1.claim_text
    assert "观察:" in step1.claim_text and "理由:" in step1.claim_text
    assert "预期验证" not in step1.claim_text
    assert "形成发现" in step1.claim_text
    assert step1.linked_evidence_ids == ["EV_abc123"]

    step2 = next(c for c in claims if c.claim_text.startswith("[step 2]"))
    assert "假设调整" in step2.claim_text
    assert "planet_gear_local_fault (delta=+0.16)" in step2.claim_text
    assert step2.linked_evidence_ids == ["EV_def456"]

    step3 = next(c for c in claims if c.claim_text.startswith("[step 3]"))
    assert "收敛诊断: top=planet_gear_local_fault, severity=medium, confidence=medium" in step3.claim_text


def test_claim_text_uses_bare_ev_refs(react_context):
    claims = ReportClaimBuilder().build_reasoning_timeline_claims("R", "S", react_context)
    for c in claims:
        assert "[EV_" not in c.claim_text
    assert any("EV_abc123" in c.claim_text for c in claims)


def test_legacy_path_without_react_messages(react_context):
    by_type = {
        k: v
        for k, v in react_context["reasoning_messages_by_type"].items()
        if not k.startswith("react_")
    }
    claims = ReportClaimBuilder().build_reasoning_timeline_claims(
        "R", "S", {"reasoning_messages_by_type": by_type}
    )
    assert len(claims) == 3
    assert any("发现:" in c.claim_text for c in claims)
    assert any("调整假设" in c.claim_text for c in claims)
    assert any("推理:" in c.claim_text for c in claims)


def test_unmatched_step_falls_back_to_legacy_claim():
    msgs_by_type = {
        "react_call_skill": [_msg(1, "react_call_skill", {
            "thought": "t",
            "action": {"name": "call_skill", "args": {"name": "welch_psd"}},
            "observation_status": "success",
        })],
        "finding": [_msg(9, "finding", {"text": "孤立发现", "evidence_ids": []})],
    }
    claims = ReportClaimBuilder().build_reasoning_timeline_claims(
        "R", "S", {"reasoning_messages_by_type": msgs_by_type}
    )
    assert len(claims) == 2
    assert any("发现: 孤立发现" in c.claim_text for c in claims)


def test_section_renders_two_layers(react_context):
    claims = ReportClaimBuilder().build_reasoning_timeline_claims("R", "S", react_context)
    body = ReportSectionBuilder().build_reasoning_timeline(None, react_context, claims)
    assert "决策摘要时间线" in body
    assert "完整专家分析记录" in body
    # 3 步内层 <details> + 1 个外层整体折叠 (expert-log)
    assert body.count("<details") == 4
    assert '<details markdown="1" class="expert-log">' in body
    assert "展开完整记录 · 3 steps" in body
    assert '<details markdown="1">' in body
    # 完整层保留 thought 原文 (含全部小标题段落), 但 EV 引用裸化
    assert "【预期验证】违规能量比显著则支持局部故障。" in body
    assert "EV_abc123" in body
    assert "[EV_" not in body


def test_section_placeholder_when_no_messages():
    body = ReportSectionBuilder().build_reasoning_timeline(None, {}, [])
    assert "无 LLM 思路记录" in body


def test_summarize_thought_extracts_headed_sections():
    s = summarize_thought(DETAILED_THOUGHT)
    assert s.startswith("观察: ")
    assert "理由: " in s
    assert "预期验证" not in s
    assert "[EV_" not in s and "EV_abc123" in s


def test_summarize_thought_fallback_without_headings():
    text = "plain thought without headings " * 40
    s = summarize_thought(text)
    assert s.endswith("…")
    assert len(s) <= 500


def test_docx_strips_details_markup():
    md = '<details markdown="1">\n<summary>Step 1 · call_skill(x) · success</summary>\n\n正文内容\n\n</details>'
    out = _strip_details_markup(md)
    assert "<details" not in out and "</details>" not in out
    assert "<summary>" not in out and "</summary>" not in out
    assert "Step 1 · call_skill(x) · success" in out
    assert "正文内容" in out


def test_forbidden_phrase_exempts_reasoning_trace_only():
    """reasoning_trace 是过程实录摘录, 豁免 forbidden_phrase (否定语境会被子串误杀);
    结论性 claim 仍受守卫约束."""
    from report.faithfulness_checker import FaithfulnessChecker

    cb = ReportClaimBuilder()
    checker = FaithfulnessChecker()
    trace = cb._claim(
        report_id="R", section_id="S", claim_type="reasoning_trace",
        claim_text="[step 1] 决策依据: 当前证据尚不能确诊, 也绝非必然结论",
    )
    assert [i.rule_name for i in checker.check_claim(trace)] == []

    conclusion = cb._claim(
        report_id="R", section_id="S", claim_type="final_conclusion_claim",
        claim_text="必然为行星轮局部故障",
    )
    assert "forbidden_phrase" in [i.rule_name for i in checker.check_claim(conclusion)]
