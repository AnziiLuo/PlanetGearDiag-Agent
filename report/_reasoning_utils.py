"""agent_messages (react_* ReAct 实录) 的共享解析工具.

被 ReportClaimBuilder (决策摘要时间线 claim) 与 ReportSectionBuilder
(完整专家分析记录直渲染) 共用. 设计约束见 报告详细思路修改方案.md:
- 完整 thought 不进 claim (claim_text 会被 confidence_language_guard /
  recommendation_guard / citation_linker 扫描, 原始措辞会误触发告警);
- 证据引用一律裸写 EV_xxx (figure_inliner 按 [EV_xxx] 方括号锚插图且
  一图全局只插一次, 方括号会把证据章节的图抢占到 timeline 章节).
"""
from __future__ import annotations

import json
import re
from typing import Any

_EV_ANCHOR_RE = re.compile(r"\[(EV_[A-Za-z0-9_]+)\]")

_THOUGHT_HEADING_RE = re.compile(r"【([^】]{1,20})】")


def msg_step(msg: dict[str, Any]) -> int:
    try:
        return int(msg.get("step_index", -1))
    except (TypeError, ValueError):
        return -1


def msg_payload(msg: dict[str, Any]) -> dict[str, Any]:
    content = msg.get("content") or ""
    if isinstance(content, dict):
        return content
    try:
        obj = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return {"text": str(content)}
    return obj if isinstance(obj, dict) else {"text": str(obj)}


def collect_react_messages(
    msgs_by_type: dict[str, list[dict[str, Any]]] | None,
) -> list[dict[str, Any]]:
    """收集全部 react_* 消息并按 step_index 排序."""
    collected = [
        m
        for mtype, msgs in (msgs_by_type or {}).items()
        if isinstance(mtype, str) and mtype.startswith("react_")
        for m in (msgs or [])
        if m
    ]
    return sorted(collected, key=msg_step)


def bare_ev_refs(text: str) -> str:
    return _EV_ANCHOR_RE.sub(r"\1", text)


def action_label(payload: dict[str, Any], msg: dict[str, Any]) -> str:
    action = payload.get("action") if isinstance(payload.get("action"), dict) else {}
    name = str((action or {}).get("name") or "").strip()
    if not name:
        mtype = str(msg.get("message_type") or "")
        name = mtype[len("react_"):] if mtype.startswith("react_") else (mtype or "?")
    args = (action or {}).get("args")
    target = str(args.get("name") or "").strip() if isinstance(args, dict) else ""
    if target and target != name:
        return f"{name}({target})"
    return name


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def summarize_thought(thought: str, *, max_chars: int = 480) -> str:
    """detailed thought 摘要: 按【小标题】切段取「当前观察 + 动作理由」.

    concise 模式 / deterministic core chain 的 thought 没有小标题, 退化为
    截断原文.
    """
    text = bare_ev_refs(str(thought or "").strip())
    if not text:
        return ""
    matches = list(_THOUGHT_HEADING_RE.finditer(text))
    if matches:
        sections: dict[str, str] = {}
        for i, m in enumerate(matches):
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            sections.setdefault(m.group(1), text[start:end].strip())
        observed = sections.get("当前观察") or ""
        rationale = sections.get("动作理由") or ""
        if observed or rationale:
            parts: list[str] = []
            if observed:
                parts.append("观察: " + _clip(observed, 260))
            if rationale:
                parts.append("理由: " + _clip(rationale, 200))
            return " ".join(parts)
    return _clip(text, max_chars)
