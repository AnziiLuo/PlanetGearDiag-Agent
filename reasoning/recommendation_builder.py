"""阶段四:简易下一步问题生成器(旧版兼容)。

阶段 4 引入了 ``next_question_generator``(YAML 驱动)和
``next_best_action_recommender``(skill 推荐)。本模块仅作为
HypothesisAgent 内部使用的"备用入口",在 next_best_questions
为空时把 missing_evidence 直接转写成自然语言问题,避免空字段。
"""
from __future__ import annotations

from schemas.hypothesis_schema import HypothesisState


def build_next_questions(hypothesis: HypothesisState) -> list[str]:
    """返回最多 5 条下一步问题,优先沿用 hypothesis.next_best_questions。"""
    questions = list(hypothesis.next_best_questions)
    if not questions and hypothesis.missing_evidence:
        # 缺失证据简单转换为问题(取前两条,避免噪音)
        questions.extend([f"Can we obtain: {item}?" for item in hypothesis.missing_evidence[:2]])
    return questions[:5]
