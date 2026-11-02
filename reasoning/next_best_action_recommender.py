"""阶段四：下一步动作推荐器(NextBestActionRecommender)。

把 NextDiagnosticQuestion 转换成"可执行 skill 列表 + precondition 状态",供
阶段 5 的 ToolSelector 使用。

阶段 4 第一版的判断比较粗:仅检查"问题中提到 tachometer/order"且当前
``tachometer_available=False`` 时阻塞,后续可以接入 PreconditionEvaluator。
"""
from __future__ import annotations

from typing import Any

from schemas.next_question_schema import NextDiagnosticQuestion


def recommend_action(
    question: NextDiagnosticQuestion,
    *,
    tachometer_available: bool = False,
    data_quality: str = "ok",
) -> dict[str, Any]:
    """针对单个下一步问题,给出 skill 推荐与阻塞原因。

    返回结构:
    ```
    {
      "recommended_skills": ["..."],
      "precondition_status": "ok" | "blocked",
      "blocking_issues": ["..."],
      "alternative_skills": ["..."],
      "reason": "..."
    }
    ```
    """
    blocking: list[str] = []
    alternative_skills: list[str] = []

    suggested_blob = " ".join(question.suggested_skills or [])
    haystack = " ".join([question.question_text.lower(), suggested_blob.lower()])
    requires_tach = any(keyword in haystack for keyword in ["tach", "order", "angular_resampler", "order_envelope"])
    if requires_tach and not tachometer_available:
        blocking.append("缺少可用 tachometer / phase reference")
        alternative_skills.extend([
            "tacholess_order_tracking",
            "time_frequency_peak_tracking",
        ])

    if data_quality == "poor":
        blocking.append("数据质量较差,需要先补数据或重新采样")

    return {
        "recommended_skills": list(question.suggested_skills),
        "precondition_status": "blocked" if blocking else "ok",
        "blocking_issues": blocking,
        "alternative_skills": alternative_skills,
        "reason": question.reason or "基于缺失证据自动生成",
        "expected_information_gain": question.expected_information_gain,
        "priority": question.priority,
    }


def recommend_next_actions(
    questions: list[NextDiagnosticQuestion],
    *,
    tachometer_available: bool = False,
    data_quality: str = "ok",
) -> list[dict[str, Any]]:
    """对一组下一步问题逐个生成推荐。"""
    return [
        recommend_action(question, tachometer_available=tachometer_available, data_quality=data_quality)
        for question in questions
    ]
