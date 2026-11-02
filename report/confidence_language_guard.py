from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from report.localization import tr

from schemas.report_claim_schema import ReportClaim


def load_claim_policy(path: str | Path = "configs/claim_policy.yaml") -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as f:
        return yaml.safe_load(f).get("claim_policy", {})


CONFIDENCE_PHRASES_DEFAULT = {
    "very_low": "证据很弱，不能支持该假设",
    "low": "证据较弱，仅作为可能性提示",
    "low_to_medium": "存在一定支持，但不足以形成明确判断",
    "medium": "证据中等，支持该候选解释，但仍需复核",
    "medium_to_high": "证据较强，但仍需结合现场复核",
    "high": "多源证据一致，具有较高支持度",
}

FORBIDDEN_DEFAULT = ("100% 确定", "必然", "完全证明", "已确诊", "一定是", "无疑是")


def _normalize(text: str) -> str:
    """P2 (故障诊断分析优化.md): 归一化后再匹配 —— 纯子串匹配可被空格/全角空格/
    大小写插入轻易绕过 ("100 % 确定" / "Definitely  Confirmed")。"""
    return re.sub(r"[\s　]+", "", (text or "").lower())


class ConfidenceLanguageGuard:
    """Audits and rewrites claim_text so it matches the supported confidence level."""

    def __init__(self, policy: dict[str, Any] | None = None) -> None:
        self.policy = policy or load_claim_policy()
        self.forbidden_phrases = tuple(self.policy.get("forbidden_phrases", FORBIDDEN_DEFAULT))
        self.phrase_map = self.policy.get("confidence_to_phrase_zh", CONFIDENCE_PHRASES_DEFAULT)
        self._forbidden_normalized = tuple((p, _normalize(p)) for p in self.forbidden_phrases)

    def find_forbidden_in_text(self, text: str) -> list[str]:
        """对任意文本 (claim / RAG 引文 / 段落) 做禁词检查。"""
        normalized = _normalize(text)
        return [orig for orig, norm in self._forbidden_normalized if norm and norm in normalized]

    def find_forbidden(self, claim: ReportClaim) -> list[str]:
        return self.find_forbidden_in_text(claim.claim_text)

    def is_probability_phrasing(self, claim: ReportClaim) -> bool:
        text = claim.claim_text
        if claim.support_score is None:
            return False
        return ("概率" in text) or ("probability" in text.lower())

    def suggest_phrase(self, level: str | None) -> str:
        if not level:
            return tr(self.phrase_map.get("low_to_medium", ""))
        return tr(self.phrase_map.get(level, level))

    _OVERCONFIDENT_MARKERS = (
        "确诊",
        "确定",
        "明确为",
        "无疑",
        "100%",
        "毫无疑问",
        "肯定是",
        # P2: 英文变体 (子串匹配, 经 _normalize 大小写/空格不敏感)
        "definitely",
        "certainly",
        "beyonddoubt",
        "confirmeddiagnosis",
    )

    def overconfident_for_level(self, claim: ReportClaim) -> bool:
        if claim.confidence_level not in (None, "high", "medium_to_high"):
            normalized = _normalize(claim.claim_text)
            for marker in self._OVERCONFIDENT_MARKERS:
                if _normalize(marker) in normalized:
                    return True
        return False
