"""阶段四：下一步诊断问题生成器(NextQuestionGenerator)。

读取 ``configs/next_question_rules.yaml`` 模板表,根据缺失证据触发对应问题。
对每个候选问题计算综合 priority,排序后返回。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from core.ids import new_edge_id
from reasoning.evidence_gap_analyzer import analyze_gaps
from reasoning.localization import Language, localize_system_text
from schemas.hypothesis_schema import HypothesisState
from schemas.next_question_schema import NextDiagnosticQuestion, NextQuestionType

# 默认 next_question_rules.yaml 的位置
DEFAULT_RULES_PATH = Path(__file__).resolve().parents[1] / "configs" / "next_question_rules.yaml"


def _new_question_id() -> str:
    """生成 ``DQ_xxx`` 形式的 question_id(沿用 edge id 前缀避免引入新前缀)。"""
    return new_edge_id().replace("EDGE_", "DQ_", 1)


def _question_type_from_template_key(key: str) -> NextQuestionType:
    """模板 key → NextQuestionType 的简单映射。"""
    mapping: dict[str, NextQuestionType] = {
        "order_domain_verification": "order_domain_verification",
        "multi_segment_repeatability": "multi_segment_repeatability",
        "envelope_band_check": "envelope_verification",
        "tsa_verification": "tsa_verification",
        "bearing_geometry_check": "frequency_verification",
        "context_completion": "context_completion",
        "alternative_cause_check": "alternative_cause_check",
    }
    return mapping.get(key, "hypothesis_discrimination")


def load_rules(path: str | Path | None = None) -> dict[str, Any]:
    """加载 next_question_rules.yaml(允许覆盖路径以便测试)。"""
    rules_path = Path(path) if path else DEFAULT_RULES_PATH
    if not rules_path.exists():
        return {"question_templates": {}, "priority_weights": {}}
    with rules_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def generate_next_questions(
    session_id: str,
    hypotheses: list[HypothesisState],
    *,
    rules_path: str | Path | None = None,
    max_questions: int = 5,
    language: Language = "zh",
) -> list[NextDiagnosticQuestion]:
    """根据当前 hypotheses 与缺失证据,生成 NextDiagnosticQuestion 列表。

    生成步骤:
    1. 用 ``analyze_gaps`` 取得 top-k 假设的缺失证据。
    2. 对照 ``next_question_rules.yaml`` 模板,匹配触发关键字。
    3. 对每个匹配的问题计算 priority = score * info_gain。
    4. 按 priority 降序截取前 ``max_questions`` 条。
    """
    rules = load_rules(rules_path)
    templates: dict[str, Any] = rules.get("question_templates", {}) or {}
    weights: dict[str, float] = rules.get("priority_weights", {}) or {}

    gaps = analyze_gaps(hypotheses)
    questions: list[NextDiagnosticQuestion] = []

    for hyp_name, gap_items in gaps.items():
        hypothesis = next((item for item in hypotheses if item.name == hyp_name), None)
        if hypothesis is None:
            continue
        for gap in gap_items:
            for tpl_key, template in templates.items():
                triggers = [trigger.lower() for trigger in template.get("triggered_when_missing", [])]
                if not any(trigger in gap["evidence_name"].lower() for trigger in triggers):
                    continue
                info_gain = float(template.get("expected_information_gain", 0.5))
                priority = max(0.0, min(1.0, hypothesis.current_score * info_gain * weights.get("hypothesis_score", 1.0)))
                questions.append(
                    NextDiagnosticQuestion(
                        question_id=_new_question_id(),
                        session_id=session_id,
                        question_text=localize_system_text(template.get("text", "下一步检查"), language),
                        question_type=_question_type_from_template_key(tpl_key),
                        related_hypotheses=[hyp_name],
                        expected_information_gain=info_gain,
                        priority=priority,
                        suggested_skills=list(template.get("suggested_skills", [])),
                        required_preconditions=[],
                        reason=localize_system_text(gap["reason"], language),
                    )
                )

    # 去重:同一 question_text 只保留 priority 最高的一条
    deduped: dict[str, NextDiagnosticQuestion] = {}
    for question in sorted(questions, key=lambda item: item.priority, reverse=True):
        deduped.setdefault(question.question_text, question)

    return list(deduped.values())[: max(0, max_questions)]
