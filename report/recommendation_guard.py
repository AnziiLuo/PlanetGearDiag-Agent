from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from schemas.report_claim_schema import ReportClaim


def load_claim_policy(path: str | Path = "configs/claim_policy.yaml") -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as f:
        return yaml.safe_load(f).get("claim_policy", {})


HIGH_RISK_KEYWORDS_DEFAULT = ("停机", "更换", "维修工单", "降载", "shutdown", "replace")


class RecommendationGuard:
    """Classifies recommendations into risk levels and flags Level 3 items."""

    def __init__(self, policy: dict[str, Any] | None = None) -> None:
        self.policy = policy or load_claim_policy()
        self.high_risk_keywords = tuple(
            self.policy.get("high_risk_recommendation_keywords", HIGH_RISK_KEYWORDS_DEFAULT)
        )

    def classify(self, claim: ReportClaim) -> str:
        if claim.claim_type != "recommendation_claim":
            return "non_recommendation"
        text = claim.claim_text or ""
        # claim_text high-risk keywords always escalate to level3, even if a
        # preset recommendation_level is lower. This closes a gap where a user
        # editing claim_text via PATCH /api/report-claims/{id} could otherwise
        # bypass the HumanReview gate by leaving an old level1/level2 preset.
        if any(k in text for k in self.high_risk_keywords):
            return "level3_maintenance"
        if claim.recommendation_level:
            return claim.recommendation_level
        if any(k in text for k in ("内窥", "颗粒", "停机检查", "重点复测")):
            return "level2_inspection"
        return "level1_analysis"

    def is_high_risk(self, claim: ReportClaim) -> bool:
        return self.classify(claim) == "level3_maintenance"
