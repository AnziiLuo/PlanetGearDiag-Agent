from __future__ import annotations

import re
from typing import Any

from core.ids import new_report_validation_issue_id
from report.confidence_language_guard import ConfidenceLanguageGuard
from schemas.report_claim_schema import ReportClaim
from schemas.report_validation_schema import ReportValidationIssue

_SENTENCE_SPLIT = re.compile(r"[。；;!？?\n]")
_FAULT_WORDS = ("故障", "损伤", "裂纹", "断齿", "剥落", "点蚀", "缺陷")
_CONCLUSION_WORDS = ("诊断", "结论", "确诊", "判定为", "本次", "该设备", "该齿轮箱")
# 机理谓词: "必然会激发/必然伴随/必然产生…" 是文献对物理规律的陈述, 不是对本次结论的断言。
_MECHANISM_NEXT = ("会", "将", "伴随", "产生", "激发", "出现", "导致", "引起", "表现", "在", "使")
# 技术术语中性化: "故障特征频率"等术语含"故障"字样, 但不构成故障判定
# (2026-07-13 误伤实证: "必然会在包络谱中激发出故障特征频率 f_pf" 被升级 blocking)。
_TERM_NEUTRALIZE = ("故障特征频率", "故障频率", "故障特征", "损伤特征")


def _targets_diagnosis(text: str, hits: list[str] | tuple[str, ...]) -> bool:
    """判断绝对化措辞是否指向诊断结论（而非转述文献机理）。

    启发式：取命中词所在句子——
    - 句内出现结论/判定语境词 → 指向诊断;
    - 命中词后紧跟机理谓词 ("必然会/将/伴随/产生…") → 机理陈述, 放行;
    - 否则命中词后短距离内出现故障类名词 ("必然是行星轮故障") → 指向诊断;
      距离窗内先中性化技术术语 ("故障特征频率" 的 "故障" 不算判定)。
    """
    for sentence in _SENTENCE_SPLIT.split(text or ""):
        for hit in hits:
            if hit not in sentence:
                continue
            if any(w in sentence for w in _CONCLUSION_WORDS):
                return True
            after = sentence.split(hit, 1)[1].lstrip()
            if after.startswith(_MECHANISM_NEXT):
                continue
            tail = after[:24]
            for term in _TERM_NEUTRALIZE:
                tail = tail.replace(term, "")
            if any(w in tail for w in _FAULT_WORDS):
                return True
    return False


class FaithfulnessChecker:
    """Detect overclaim, missing support, and probability-language patterns."""

    def __init__(self, language_guard: ConfidenceLanguageGuard | None = None) -> None:
        self.language_guard = language_guard or ConfidenceLanguageGuard()

    def check_claim(
        self, claim: ReportClaim, context: dict[str, Any] | None = None
    ) -> list[ReportValidationIssue]:
        context = context or {}
        issues: list[ReportValidationIssue] = []

        # 1. final conclusion overclaim
        if claim.claim_type == "final_conclusion_claim" and self.language_guard.overconfident_for_level(claim):
            issues.append(
                ReportValidationIssue(
                    issue_id=new_report_validation_issue_id(),
                    rule_name="overconfident_language",
                    severity="high",
                    message="结论措辞超过了当前假设置信等级。",
                    claim_id=claim.claim_id,
                    suggested_fix="将措辞改为“支持”“倾向于”“候选解释之一”等保守表达。",
                    blocking_finalization=True,
                )
            )

        # 2. forbidden absolute phrasing
        # reasoning_trace 豁免: 它是 ReAct 过程实录的摘录 (记录"当时怎么想", 常含
        # "尚不能确诊"等否定语境, 子串匹配会误杀), 不是报告对外的结论性主张 —
        # 与 NarrativeRewriter 跳过 reasoning_timeline 的"原汁原味"原则对偶。
        # 修法六.2 (固定覆盖链问题分析 §11): knowledge_claim (RAG 引文) 转述文献物理规律
        # ("X 机制必然产生 Y 现象") 不构成对本次诊断结论的绝对化断言, 降为 low 非阻断;
        # 仅当绝对化措辞指向诊断结论/故障判定时维持 high 阻断。
        if claim.claim_type != "reasoning_trace":
            forbidden_hits = self.language_guard.find_forbidden(claim)
            if forbidden_hits:
                if claim.claim_type == "knowledge_claim" and not _targets_diagnosis(
                    claim.claim_text, forbidden_hits
                ):
                    issues.append(
                        ReportValidationIssue(
                            issue_id=new_report_validation_issue_id(),
                            rule_name="forbidden_phrase",
                            severity="low",
                            message=(
                                f"RAG 知识引文含绝对化措辞（机理陈述，未指向本次诊断结论）："
                                f"{', '.join(forbidden_hits)}"
                            ),
                            claim_id=claim.claim_id,
                            suggested_fix="转述文献物理规律可保留；若该措辞实际指向诊断结论请改写。",
                            blocking_finalization=False,
                        )
                    )
                else:
                    issues.append(
                        ReportValidationIssue(
                            issue_id=new_report_validation_issue_id(),
                            rule_name="forbidden_phrase",
                            severity="high",
                            message=f"使用了被禁止的绝对化表达：{', '.join(forbidden_hits)}",
                            claim_id=claim.claim_id,
                            suggested_fix="替换为更稳健的表达；非专家签署不允许使用绝对化措辞。",
                            blocking_finalization=True,
                        )
                    )

        # 3. support_score expressed as probability
        if self.language_guard.is_probability_phrasing(claim):
            issues.append(
                ReportValidationIssue(
                    issue_id=new_report_validation_issue_id(),
                    rule_name="probability_language_for_support_score",
                    severity="medium",
                    message="将支持分数描述为概率，需改为支持度/置信等级表达。",
                    claim_id=claim.claim_id,
                    suggested_fix="将“概率”/“probability”改为“支持分数”或“证据支持等级”。",
                )
            )

        # 4. F2 (PoC改进建议): anchored_query 引用降权 —— 确认式提问 ("已确定 X…")
        # 产生的 RAG claim 是锚定偏误产物 (旧服务端 Q3/Q4 实证), 不得作为强依据。
        anchored_rag_ids = {
            rc.get("rag_claim_id")
            for rc in (context.get("rag_claims") or [])
            if isinstance(rc, dict) and "anchored_query" in (rc.get("limitations") or [])
        }
        anchored_rag_ids.discard(None)
        if anchored_rag_ids and set(claim.linked_rag_claim_ids or []) & anchored_rag_ids:
            issues.append(
                ReportValidationIssue(
                    issue_id=new_report_validation_issue_id(),
                    rule_name="anchored_query_citation",
                    severity="medium",
                    message="该声明引用的 RAG 依据来自确认式提问 (anchored_query), 存在锚定偏误, 证明力降权。",
                    claim_id=claim.claim_id,
                    suggested_fix="用 disconfirmation 形式重新检索 (若结论不成立应看到什么), 或弱化该声明措辞。",
                )
            )

        return issues

    def check_claims(
        self, claims: list[ReportClaim], context: dict[str, Any] | None = None
    ) -> list[ReportValidationIssue]:
        result: list[ReportValidationIssue] = []
        for c in claims:
            result.extend(self.check_claim(c, context))
        return result
