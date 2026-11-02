from __future__ import annotations

import re
from datetime import datetime, timezone

from core.ids import new_claim_verification_id
from schemas.claim_verification_schema import ClaimVerificationResult


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


_TOKEN_RE = re.compile(r"[\w]+", re.UNICODE)
_STOP_WORDS = {
    "the",
    "and",
    "a",
    "of",
    "to",
    "in",
    "on",
    "for",
    "is",
    "are",
    "be",
    "by",
    "with",
    "as",
    "an",
    "or",
    "this",
    "that",
    "may",
    "can",
}


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in _TOKEN_RE.findall(text or "") if t.lower() not in _STOP_WORDS and len(t) > 2}


_CONTRADICTION_HINTS = (
    "however",
    "contrary",
    "but ",
    "should not",
    "fails",
    "not applicable",
    "并不",
    "不能",
    "不应",
)


class ClaimVerifier:
    """阶段六:基于 token overlap 的 claim 校验器(规则版基线)。

    立场(规划 14.3 节):
    - 阶段 6 不强制使用 LLM 校验,先用确定性 token overlap 控制成本;
    - 后续可换 LLM verifier,但接口保持一致(supported / partially / unsupported /
      contradicted / insufficient_context),并且必须保留 source 文本;
    - 命中 ``_CONTRADICTION_HINTS`` 中的关键词 → status=contradicted,
      用来识别 "however / 不能 / 并不 / fails" 之类反向措辞。

    阀值含义:
    - ``supported_threshold``  : overlap >= 该值 → ``supported``
    - ``partial_threshold``    : overlap >= 该值 → ``partially_supported``
    - ``unsupported_threshold``: 低于该值 → ``unsupported``
    - 中间区域 → ``insufficient_context``,触发再检索或人工补充。
    """

    def __init__(
        self,
        supported_threshold: float = 0.35,
        partial_threshold: float = 0.15,
        unsupported_threshold: float = 0.05,
    ) -> None:
        self.supported_threshold = supported_threshold
        self.partial_threshold = partial_threshold
        self.unsupported_threshold = unsupported_threshold

    def verify(
        self,
        claim_text: str,
        source_texts: list[str],
        rag_claim_id: str | None = None,
        source_ids: list[str] | None = None,
    ) -> ClaimVerificationResult:
        claim_terms = _tokens(claim_text)
        if not source_texts or not claim_terms:
            return self._build_result(
                claim_text,
                status="insufficient_context",
                explanation="empty source or claim",
                confidence=0.0,
                rag_claim_id=rag_claim_id,
                supporting=[],
                contradicting=[],
            )

        joined_sources = " ".join(source_texts)
        source_terms = _tokens(joined_sources)
        if not source_terms:
            return self._build_result(
                claim_text,
                status="insufficient_context",
                explanation="source has no usable tokens",
                confidence=0.0,
                rag_claim_id=rag_claim_id,
                supporting=[],
                contradicting=[],
            )

        overlap = len(claim_terms & source_terms) / max(len(claim_terms), 1)
        claim_lower = claim_text.lower()
        source_lower = joined_sources.lower()
        source_has_contradiction = any(hint in source_lower for hint in _CONTRADICTION_HINTS)
        claim_has_contradiction = any(hint in claim_lower for hint in _CONTRADICTION_HINTS)
        # Source contains explicit negation but the claim does not — likely contradicted.
        contradicted = source_has_contradiction and not claim_has_contradiction

        if contradicted:
            status = "contradicted"
        elif overlap >= self.supported_threshold:
            status = "supported"
        elif overlap >= self.partial_threshold:
            status = "partially_supported"
        elif overlap >= self.unsupported_threshold:
            status = "unsupported"
        else:
            status = "insufficient_context"

        warnings: list[str] = []
        if status == "partially_supported":
            warnings.append("partial_support_reduce_confidence")
        if status == "contradicted":
            warnings.append("contradicted_by_source")

        ids = list(source_ids or [])
        return self._build_result(
            claim_text,
            status=status,
            explanation=f"term_overlap={overlap:.3f}",
            confidence=min(1.0, overlap + (0.10 if status == "supported" else 0.0)),
            rag_claim_id=rag_claim_id,
            supporting=ids if status in {"supported", "partially_supported"} else [],
            contradicting=ids if status == "contradicted" else [],
            warnings=warnings,
        )

    @staticmethod
    def _build_result(
        claim_text: str,
        *,
        status: str,
        explanation: str,
        confidence: float,
        rag_claim_id: str | None,
        supporting: list[str],
        contradicting: list[str],
        warnings: list[str] | None = None,
    ) -> ClaimVerificationResult:
        return ClaimVerificationResult(
            verification_id=new_claim_verification_id(),
            claim_text=claim_text,
            status=status,  # type: ignore[arg-type]
            supporting_source_ids=supporting,
            contradicting_source_ids=contradicting,
            explanation=explanation,
            confidence=confidence,
            warnings=list(warnings or []),
            rag_claim_id=rag_claim_id,
            created_at=utcnow_naive(),
        )
