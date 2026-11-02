"""EvidenceObject 构造助手。

这个模块把构造收敛到一个函数 ``build_evidence`` 与一个 fluent helper ``EvidenceBuilder``。
不强制要求老代码迁移；新写 skill 时优先用本模块。
"""
from __future__ import annotations

from typing import Any

from core.ids import new_evidence_id
from schemas.evidence_schema import EvidenceObject, EvidenceSupport


class EvidenceBuilder:
    """链式构造一个 EvidenceObject。

    每个 with_* 方法都返回 ``self``，最后调用 ``build`` 返回 ``EvidenceObject``。
    适合在 skill 里写出能直接看出 *证据 → 假设支持 → 局限* 这条链路的代码。
    """

    def __init__(self, *, session_id: str, evidence_type: str, method: str):
        self._session_id = session_id
        self._evidence_type = evidence_type
        self._method = method
        self._observed: dict[str, Any] = {}
        self._supports: list[EvidenceSupport] = []
        self._refutes: list[EvidenceSupport] = []
        self._does_not_prove: list[str] = []
        self._limitations: list[str] = []
        self._assumptions: list[str] = []
        self._quality_flags: list[str] = []
        self._next_questions: list[str] = []
        self._confidence_hint: float = 0.5

    # --- fluent setters ---
    def with_observed(self, observed: dict[str, Any]) -> "EvidenceBuilder":
        self._observed = dict(observed)
        return self

    def with_confidence_hint(self, value: float) -> "EvidenceBuilder":
        self._confidence_hint = max(0.0, min(1.0, value))
        return self

    def supports(self, hypothesis: str, strength: float) -> "EvidenceBuilder":
        self._supports.append(EvidenceSupport(hypothesis=hypothesis, support_strength=strength))
        return self

    def refutes(self, hypothesis: str, strength: float) -> "EvidenceBuilder":
        self._refutes.append(EvidenceSupport(hypothesis=hypothesis, support_strength=strength))
        return self

    def does_not_prove(self, *items: str) -> "EvidenceBuilder":
        self._does_not_prove.extend(items)
        return self

    def with_limitations(self, *items: str) -> "EvidenceBuilder":
        self._limitations.extend(items)
        return self

    def with_assumptions(self, *items: str) -> "EvidenceBuilder":
        self._assumptions.extend(items)
        return self

    def with_quality_flags(self, *items: str) -> "EvidenceBuilder":
        self._quality_flags.extend(items)
        return self

    def with_followups(self, *questions: str) -> "EvidenceBuilder":
        self._next_questions.extend(questions)
        return self

    def build(self) -> EvidenceObject:
        return EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=self._session_id,
            evidence_type=self._evidence_type,
            method=self._method,
            confidence_hint=self._confidence_hint,
            observed=self._observed,
            supports=list(self._supports),
            refutes=list(self._refutes),
            does_not_prove=list(self._does_not_prove),
            limitations=list(self._limitations),
            assumptions=list(self._assumptions),
            quality_flags=list(self._quality_flags),
            recommended_next_questions=list(self._next_questions),
        )


def build_evidence(
    *,
    session_id: str,
    evidence_type: str,
    method: str,
    observed: dict[str, Any],
    supports: list[tuple[str, float]] | None = None,
    refutes: list[tuple[str, float]] | None = None,
    does_not_prove: list[str] | None = None,
    limitations: list[str] | None = None,
    confidence_hint: float = 0.5,
) -> EvidenceObject:
    """一行式 EvidenceObject 构造器，适合简单 skill。

    复杂 skill 或者需要逐步追加字段的，建议改用 :class:`EvidenceBuilder`。
    """
    builder = EvidenceBuilder(
        session_id=session_id,
        evidence_type=evidence_type,
        method=method,
    ).with_observed(observed).with_confidence_hint(confidence_hint)

    for hyp, strength in supports or []:
        builder.supports(hyp, strength)
    for hyp, strength in refutes or []:
        builder.refutes(hyp, strength)
    if does_not_prove:
        builder.does_not_prove(*does_not_prove)
    if limitations:
        builder.with_limitations(*limitations)
    return builder.build()
