from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from core.ids import new_report_validation_id, new_report_validation_issue_id
from report.confidence_language_guard import ConfidenceLanguageGuard
from report.faithfulness_checker import FaithfulnessChecker
from report.recommendation_guard import RecommendationGuard
from schemas.report_claim_schema import ReportClaim
from schemas.report_schema import ReportRecord
from schemas.report_section_schema import ReportSection
from schemas.report_validation_schema import (
    ReportValidationIssue,
    ReportValidationResult,
)


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def load_validation_config(path: str | Path = "configs/report_validation.yaml") -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as f:
        return yaml.safe_load(f).get("validation", {})


def _rule_enabled(rules: dict[str, Any], name: str, default: bool = True) -> bool:
    rule = rules.get(name) or {}
    return bool(rule.get("enabled", default))


def _rule_severity(rules: dict[str, Any], name: str, default: str = "medium") -> str:
    rule = rules.get(name) or {}
    return rule.get("severity", default)


def _has_band_source(evidence: dict[str, Any]) -> bool:
    """An envelope evidence has a documented band source if either the
    ``selected_band`` list (written by ``dsp.envelope.envelope_spectrum``) is
    populated, or ``observed.parameters`` carries explicit ``low_hz/high_hz``.
    """
    observed = evidence.get("observed") or {}
    if not isinstance(observed, dict):
        return False
    selected_band = observed.get("selected_band")
    if isinstance(selected_band, (list, tuple)) and len(selected_band) >= 2:
        low, high = selected_band[0], selected_band[1]
        if low is not None and high is not None:
            return True
    params = observed.get("parameters") or {}
    if isinstance(params, dict):
        low = params.get("low_hz")
        high = params.get("high_hz")
        if low is not None and high is not None:
            return True
    return False


_STATIONARY_SPECTRUM_TOKENS = ("fft", "psd", "welch", "spectrum")
_NON_STATIONARY_EXEMPTIONS = ("envelope", "order", "cepstrum", "tsa", "cyclic")


def _is_stationary_spectrum_method(method: str) -> bool:
    """True for plain stationary-spectrum methods (FFT/PSD/Welch/spectrum) that
    require an explicit variable-speed warning. Order-tracked, envelope, TSA,
    cepstrum and cyclostationary methods are exempt because they handle speed
    variation by construction.
    """
    if not method:
        return False
    if any(x in method for x in _NON_STATIONARY_EXEMPTIONS):
        return False
    return any(tok in method for tok in _STATIONARY_SPECTRUM_TOKENS)


class ReportValidator:
    """Top-level validator orchestrating all faithfulness / coverage / linkage rules."""

    def __init__(
        self,
        validation_config: dict[str, Any] | None = None,
        language_guard: ConfidenceLanguageGuard | None = None,
        recommendation_guard: RecommendationGuard | None = None,
        faithfulness_checker: FaithfulnessChecker | None = None,
    ) -> None:
        self.validation_config = validation_config or load_validation_config()
        self.rules: dict[str, Any] = self.validation_config.get("rules", {})
        self.language_guard = language_guard or ConfidenceLanguageGuard()
        self.recommendation_guard = recommendation_guard or RecommendationGuard()
        self.faithfulness_checker = faithfulness_checker or FaithfulnessChecker(self.language_guard)

    def validate(
        self,
        report: ReportRecord,
        sections: list[ReportSection],
        claims: list[ReportClaim],
        context: dict[str, Any] | None = None,
        human_review_approved: bool = False,
    ) -> ReportValidationResult:
        context = context or {}
        issues: list[ReportValidationIssue] = []

        issues.extend(self._validate_claim_evidence_links(claims))
        issues.extend(self._validate_citation_links(claims))
        issues.extend(self._validate_high_confidence_evidence_count(claims))
        issues.extend(self._validate_required_sections(sections))
        issues.extend(self._validate_alternatives_present(sections))
        issues.extend(self._validate_recommendations(claims, human_review_approved))
        issues.extend(self.faithfulness_checker.check_claims(claims, context))
        issues.extend(self._validate_gmf_sideband_only(claims, context))
        issues.extend(self._validate_envelope_band_source(claims, context))
        issues.extend(self._validate_envelope_single_band_overclaim(claims, context))
        issues.extend(self._validate_ambiguous_stable_reference(claims, context))
        issues.extend(self._validate_benign_conclusion_with_fault_family(claims, context))
        issues.extend(self._validate_variable_speed_warning(claims, context))
        issues.extend(self._validate_speed_reference_not_misleading(sections, claims, context))
        issues.extend(self._validate_label_narrative_mismatch(sections, context))

        high = [i for i in issues if i.severity == "high"]
        medium = [i for i in issues if i.severity == "medium"]
        low = [i for i in issues if i.severity == "low"]

        if high:
            status = "failed"
        elif medium or low:
            status = "passed_with_warnings"
        else:
            status = "passed"

        return ReportValidationResult(
            validation_result_id=new_report_validation_id(),
            report_id=report.report_id,
            status=status,
            issue_count=len(issues),
            high_issue_count=len(high),
            medium_issue_count=len(medium),
            low_issue_count=len(low),
            issues=issues,
            faithfulness_score=self._faithfulness_score(issues, claims),
            citation_coverage_score=self._citation_coverage_score(claims),
            evidence_coverage_score=self._evidence_coverage_score(claims),
            confidence_language_score=self._confidence_language_score(claims, issues),
            created_at=_utcnow_naive(),
        )

    # --- individual rules -------------------------------------------------------

    def _validate_claim_evidence_links(self, claims: list[ReportClaim]) -> list[ReportValidationIssue]:
        if not _rule_enabled(self.rules, "claim_requires_evidence"):
            return []
        sev = _rule_severity(self.rules, "claim_requires_evidence", "high")
        result: list[ReportValidationIssue] = []
        for c in claims:
            if c.claim_type in (
                "evidence_claim",
                "hypothesis_claim",
                "confidence_claim",
                "final_conclusion_claim",
            ) and not c.linked_evidence_ids:
                result.append(
                    ReportValidationIssue(
                        issue_id=new_report_validation_issue_id(),
                        rule_name="claim_requires_evidence",
                        severity=sev,
                        message="该报告声明缺少 EvidenceObject 支撑。",
                        claim_id=c.claim_id,
                        suggested_fix="链接相关 EvidenceObject，或删除/弱化该声明。",
                        blocking_finalization=(sev == "high"),
                    )
                )
        return result

    def _validate_citation_links(self, claims: list[ReportClaim]) -> list[ReportValidationIssue]:
        if not _rule_enabled(self.rules, "knowledge_claim_requires_citation"):
            return []
        sev = _rule_severity(self.rules, "knowledge_claim_requires_citation", "high")
        result: list[ReportValidationIssue] = []
        for c in claims:
            if c.claim_type == "knowledge_claim" and not c.linked_citation_ids and not c.linked_rag_claim_ids:
                result.append(
                    ReportValidationIssue(
                        issue_id=new_report_validation_issue_id(),
                        rule_name="knowledge_claim_requires_citation",
                        severity=sev,
                        message="知识类声明缺少 RAGClaim / CitationRecord 支撑。",
                        claim_id=c.claim_id,
                        suggested_fix="对该 claim 触发 RAG grounding 或删除/弱化。",
                        blocking_finalization=(sev == "high"),
                    )
                )
        return result

    def _validate_high_confidence_evidence_count(
        self, claims: list[ReportClaim]
    ) -> list[ReportValidationIssue]:
        rule = self.rules.get("high_confidence_requires_multiple_evidence") or {}
        if not rule.get("enabled", True):
            return []
        sev = rule.get("severity", "high")
        min_count = int(rule.get("min_independent_evidence_count", 3))
        result: list[ReportValidationIssue] = []
        for c in claims:
            if c.claim_type in ("hypothesis_claim", "final_conclusion_claim"):
                if c.confidence_level in ("high", "medium_to_high") and len(c.linked_evidence_ids) < min_count:
                    result.append(
                        ReportValidationIssue(
                            issue_id=new_report_validation_issue_id(),
                            rule_name="high_confidence_requires_multiple_evidence",
                            severity=sev,
                            message=(
                                f"高置信结论需要至少 {min_count} 条独立证据，"
                                f"当前仅有 {len(c.linked_evidence_ids)} 条。"
                            ),
                            claim_id=c.claim_id,
                            suggested_fix="补充独立证据或将置信等级降到 medium。",
                            blocking_finalization=(sev == "high"),
                        )
                    )
        return result

    def _validate_required_sections(self, sections: list[ReportSection]) -> list[ReportValidationIssue]:
        if not _rule_enabled(self.rules, "report_must_include_limitations"):
            return []
        sev = _rule_severity(self.rules, "report_must_include_limitations", "high")
        types = {s.section_type for s in sections}
        result: list[ReportValidationIssue] = []
        if "limitations" not in types:
            result.append(
                ReportValidationIssue(
                    issue_id=new_report_validation_issue_id(),
                    rule_name="report_must_include_limitations",
                    severity=sev,
                    message="报告缺少 limitations 章节。",
                    suggested_fix="添加 limitations 章节并填写局限性。",
                    blocking_finalization=(sev == "high"),
                )
            )
        return result

    def _validate_alternatives_present(self, sections: list[ReportSection]) -> list[ReportValidationIssue]:
        rule = self.rules.get("report_must_include_alternative_explanations") or {}
        if not rule.get("enabled", True):
            return []
        sev = rule.get("severity", "medium")
        types = {s.section_type for s in sections}
        if "critique_and_alternatives" in types:
            return []
        return [
            ReportValidationIssue(
                issue_id=new_report_validation_issue_id(),
                rule_name="report_must_include_alternative_explanations",
                severity=sev,
                message="报告缺少 critique_and_alternatives 章节。",
                suggested_fix="添加 critique 章节并列出反证 / 替代解释。",
                blocking_finalization=(sev == "high"),
            )
        ]

    def _validate_recommendations(
        self, claims: list[ReportClaim], human_review_approved: bool
    ) -> list[ReportValidationIssue]:
        rule = self.rules.get("recommendation_requires_confidence_and_review") or {}
        if not rule.get("enabled", True):
            return []
        sev = rule.get("severity", "high")
        result: list[ReportValidationIssue] = []
        for c in claims:
            if c.claim_type != "recommendation_claim":
                continue
            classification = self.recommendation_guard.classify(c)
            if classification == "level3_maintenance" and not human_review_approved:
                result.append(
                    ReportValidationIssue(
                        issue_id=new_report_validation_issue_id(),
                        rule_name="recommendation_requires_confidence_and_review",
                        severity=sev,
                        message="高风险维护建议必须经过 HumanReview。",
                        claim_id=c.claim_id,
                        suggested_fix="移交人工复核或降级为 Level 2 检查建议。",
                        blocking_finalization=(sev == "high"),
                    )
                )
        return result

    def _validate_gmf_sideband_only(
        self, claims: list[ReportClaim], context: dict[str, Any]
    ) -> list[ReportValidationIssue]:
        rule = self.rules.get("gmf_sideband_cannot_localize_alone") or {}
        if not rule.get("enabled", True):
            return []
        sev = rule.get("severity", "high")
        evidence_lookup = {(e.get("evidence_id") if e else None): e for e in context.get("evidence", []) or []}
        result: list[ReportValidationIssue] = []
        for c in claims:
            if c.claim_type != "final_conclusion_claim":
                continue
            if not c.linked_evidence_ids:
                continue
            ev_methods = []
            for eid in c.linked_evidence_ids:
                ev = evidence_lookup.get(eid)
                if ev:
                    ev_methods.append(ev.get("method", ""))
            non_gmf = [m for m in ev_methods if m and "gmf" not in m.lower() and "sideband" not in m.lower()]
            only_gmf = ev_methods and not non_gmf
            if only_gmf:
                result.append(
                    ReportValidationIssue(
                        issue_id=new_report_validation_issue_id(),
                        rule_name="gmf_sideband_cannot_localize_alone",
                        severity=sev,
                        message="仅依赖 GMF 边带证据无法定位到具体部件故障。",
                        claim_id=c.claim_id,
                        suggested_fix="补充包络/阶次/TSA 等独立证据，或弱化为啮合调制现象。",
                        blocking_finalization=(sev == "high"),
                    )
                )
        return result

    def _validate_envelope_band_source(
        self, claims: list[ReportClaim], context: dict[str, Any]
    ) -> list[ReportValidationIssue]:
        rule = self.rules.get("envelope_requires_band_source") or {}
        if not rule.get("enabled", True):
            return []
        sev = rule.get("severity", "medium")
        evidence_lookup = {(e.get("evidence_id") if e else None): e for e in context.get("evidence", []) or []}
        result: list[ReportValidationIssue] = []
        for c in claims:
            if c.claim_type not in ("evidence_claim", "hypothesis_claim", "final_conclusion_claim"):
                continue
            for eid in c.linked_evidence_ids:
                ev = evidence_lookup.get(eid)
                if not ev:
                    continue
                method = (ev.get("method") or "").lower()
                if "envelope" not in method:
                    continue
                if not _has_band_source(ev):
                    result.append(
                        ReportValidationIssue(
                            issue_id=new_report_validation_issue_id(),
                            rule_name="envelope_requires_band_source",
                            severity=sev,
                            message="包络分析证据缺少 band 来源参数。",
                            claim_id=c.claim_id,
                            suggested_fix="在分析参数中明确 low_hz/high_hz 来源（共振带、SK、文献等）。",
                        )
                    )
                    break
        return result

    def _validate_envelope_single_band_overclaim(
        self, claims: list[ReportClaim], context: dict[str, Any]
    ) -> list[ReportValidationIssue]:
        """主定位证据是单带 envelope 且无多频带交叉验证聚合时, 标中等风险。

        不判 failed (severity=medium)。仅当 claim 是定位/结论类、其引用证据里有 envelope
        类证据、且该 session **不存在** envelope_multiband_consistency 聚合证据时触发 ——
        提示该定位可能受单一选带影响, 缺跨带稳定性佐证。
        """
        rule = self.rules.get("envelope_single_band_overclaim") or {}
        if not rule.get("enabled", True):
            return []
        sev = rule.get("severity", "medium")
        all_ev = context.get("evidence", []) or []
        # 已有多频带交叉验证聚合证据 → 不触发 (跨带稳定性已被记录)。
        has_aggregate = any(
            (e or {}).get("evidence_type") == "envelope_multiband_consistency" for e in all_ev
        )
        if has_aggregate:
            return []
        evidence_lookup = {(e.get("evidence_id") if e else None): e for e in all_ev}
        result: list[ReportValidationIssue] = []
        for c in claims:
            if c.claim_type not in ("hypothesis_claim", "final_conclusion_claim"):
                continue
            for eid in c.linked_evidence_ids:
                ev = evidence_lookup.get(eid)
                if not ev:
                    continue
                etype = (ev.get("evidence_type") or "").lower()
                if etype in {"envelope_periodic_impulse", "squared_envelope_periodic_impulse"}:
                    result.append(
                        ReportValidationIssue(
                            issue_id=new_report_validation_issue_id(),
                            rule_name="envelope_single_band_overclaim",
                            severity=sev,
                            message="结论以单一频带包络谱作为主定位证据, 缺多频带交叉验证 (envelope_multiband_consistency)。",
                            claim_id=c.claim_id,
                            suggested_fix="补跑 SK/FK 推荐带的 envelope_spectrum 做多频带交叉验证, 或在结论中标注该峰为单带候选。",
                        )
                    )
                    break
        return result

    def _validate_ambiguous_stable_reference(
        self, claims: list[ReportClaim], context: dict[str, Any]
    ) -> list[ReportValidationIssue]:
        """D4 (PoC改进建议): ambiguous_with 非空的 stable reference 不得单独作主定位证据。

        跨带复现验证的是"峰的存在", 不是"标签的正确" —— 7.30Hz 被误标 planet 后跨带
        复现照样拿 stable 背书 (实为 3×carrier)。同容差内存在竞争标签的 reference,
        结论引用时必须写明竞争标签, 否则标中等风险。
        """
        rule = self.rules.get("ambiguous_stable_reference_not_sole_localizer") or {}
        if not rule.get("enabled", True):
            return []
        sev = rule.get("severity", "medium")
        all_ev = context.get("evidence", []) or []
        agg = next(
            (e for e in all_ev if e and e.get("evidence_type") == "envelope_multiband_consistency"),
            None,
        )
        if agg is None:
            return []
        ambiguous_refs = [
            r
            for r in (agg.get("observed") or {}).get("stable_matched_references") or []
            if isinstance(r, dict) and r.get("ambiguous_with")
        ]
        if not ambiguous_refs:
            return []
        result: list[ReportValidationIssue] = []
        for c in claims:
            if c.claim_type not in ("hypothesis_claim", "final_conclusion_claim"):
                continue
            text = c.claim_text or ""
            for r in ambiguous_refs:
                ref_name = str(r.get("reference") or "")
                if not ref_name or ref_name not in text:
                    continue
                competitors = [str(a).split("(")[0] for a in (r.get("ambiguous_with") or [])]
                if any(comp and comp in text for comp in competitors):
                    continue
                result.append(
                    ReportValidationIssue(
                        issue_id=new_report_validation_issue_id(),
                        rule_name="ambiguous_stable_reference_not_sole_localizer",
                        severity=sev,
                        message=(
                            f"`{ref_name}` 的跨带稳定匹配在同容差内存在竞争标签 "
                            f"({', '.join(r.get('ambiguous_with') or [])}) —— 跨带复现只证明峰存在, "
                            "不证明标签正确, 不得单独作为主定位证据引用。"
                        ),
                        claim_id=c.claim_id,
                        suggested_fix="在结论中写明竞争标签并说明判别依据 (或提高分辨率/精修转速后重匹配)。",
                    )
                )
                break
        return result

    _BENIGN_TOP_HYPOTHESES = {
        "carrier_modulation_only",
        "load_fluctuation",
        "structural_resonance",
        "sensor_mount_looseness",
        "non_planetary_or_external_source",
    }

    def _validate_benign_conclusion_with_fault_family(
        self, claims: list[ReportClaim], context: dict[str, Any]
    ) -> list[ReportValidationIssue]:
        """E5 (PoC改进建议) 漏报升级路径: 良性结论 + 故障族证据并存时标中等风险。

        ground truth 教训 (方案对比.md): 手工分析把真行星裂纹读成"良性", 漏报比过报
        更危险。当 top 结论为良性类, 但 session 存在 completeness≥3 的故障谐波族
        (family_summary) 或 phasing_rule_violation 证据时, 提示"疑似局部故障未升级,
        需补测确认", 不判 failed。
        """
        rule = self.rules.get("benign_conclusion_with_fault_family") or {}
        if not rule.get("enabled", True):
            return []
        sev = rule.get("severity", "medium")
        all_ev = context.get("evidence", []) or []
        fault_family_hits: list[str] = []
        for e in all_ev:
            if not e:
                continue
            if (e.get("evidence_type") or "") == "phasing_rule_violation":
                fault_family_hits.append(f"phasing_rule_violation:{e.get('evidence_id')}")
                continue
            for fam in (e.get("observed") or {}).get("family_summary") or []:
                if not isinstance(fam, dict):
                    continue
                name = str(fam.get("name") or "").lower()
                if int(fam.get("family_completeness") or 0) >= 3 and ("local_fault" in name or "sun" in name or "planet" in name or "ring" in name):
                    fault_family_hits.append(f"family:{fam.get('name')}@{e.get('evidence_id')}")
        if not fault_family_hits:
            return []
        result: list[ReportValidationIssue] = []
        for c in claims:
            if c.claim_type != "final_conclusion_claim":
                continue
            text = (c.claim_text or "").lower()
            if any(name in text for name in self._BENIGN_TOP_HYPOTHESES) or "良性" in (c.claim_text or ""):
                result.append(
                    ReportValidationIssue(
                        issue_id=new_report_validation_issue_id(),
                        rule_name="benign_conclusion_with_fault_family",
                        severity=sev,
                        message=(
                            "良性/调制类结论与故障谐波族证据并存 (" + "; ".join(fault_family_hits[:3]) + ") —— "
                            "疑似局部故障未升级。对裂纹类故障, 漏报比过报更危险。"
                        ),
                        claim_id=c.claim_id,
                        suggested_fix="改为 suspected_requires_followup 表述, 并给出补测清单 (tach/键相、多测点、升降速段)。",
                    )
                )
        return result

    def _validate_variable_speed_warning(
        self, claims: list[ReportClaim], context: dict[str, Any]
    ) -> list[ReportValidationIssue]:
        rule = self.rules.get("variable_speed_fft_warning_required") or {}
        if not rule.get("enabled", True):
            return []
        sev = rule.get("severity", "medium")
        quality_reports = context.get("quality_reports") or []
        variable_speed = any(
            (qr or {}).get("speed_variation", {}).get("variable")
            for qr in quality_reports
        )
        if not variable_speed:
            return []
        evidence_lookup = {(e.get("evidence_id") if e else None): e for e in context.get("evidence", []) or []}
        result: list[ReportValidationIssue] = []
        for c in claims:
            if c.claim_type not in ("evidence_claim", "hypothesis_claim"):
                continue
            for eid in c.linked_evidence_ids:
                ev = evidence_lookup.get(eid)
                if not ev:
                    continue
                method = (ev.get("method") or "").lower()
                if _is_stationary_spectrum_method(method):
                    has_warning = any("variable speed" in lim.lower() or "变速" in lim for lim in (ev.get("limitations") or []))
                    if not has_warning:
                        result.append(
                            ReportValidationIssue(
                                issue_id=new_report_validation_issue_id(),
                                rule_name="variable_speed_fft_warning_required",
                                severity=sev,
                                message="变速工况下使用普通 FFT 证据，需在 limitations 中说明频率涂抹风险。",
                                claim_id=c.claim_id,
                                suggested_fix="在 EvidenceObject.limitations 添加变速 FFT 警告，或改用阶次/TSA。",
                            )
                        )
                        break
        return result

    def _validate_speed_reference_not_misleading(
        self,
        sections: list[ReportSection],
        claims: list[ReportClaim],
        context: dict[str, Any],
    ) -> list[ReportValidationIssue]:
        speed_ref = context.get("speed_reference") or (context.get("theoretical_reference") or {}).get("speed_reference") or {}
        if not isinstance(speed_ref, dict) or speed_ref.get("source") != "signal":
            return []
        text = "\n".join(
            [s.content_markdown for s in sections]
            + [c.claim_text for c in claims]
        )
        if "nominal_speed: None" not in text and "asset.gear_config.nominal_speed: None" not in text:
            return []
        return [
            ReportValidationIssue(
                issue_id=new_report_validation_issue_id(),
                rule_name="asset_nominal_speed_leak",
                severity="medium",
                message="报告在已使用 signal 级名义转速时仍输出 asset nominal_speed: None，容易误导读者。",
                suggested_fix="隐藏 asset.gear_config.nominal_speed 空值，并明确显示 signal.metadata_json.nominal_speed 来源。",
            )
        ]

    _LOCAL_FAULT_HYPS = {
        "sun_gear_local_fault",
        "ring_gear_local_fault",
        "planet_gear_local_fault",
        "planet_bearing_fault",
    }
    _HEDGING_PATTERNS = ("待判", "未唯一确定", "不意味着", "需进一步复核", "尚不能确定部位", "定位边界仍需")

    def _validate_label_narrative_mismatch(
        self,
        sections: list[ReportSection],
        context: dict[str, Any],
    ) -> list[ReportValidationIssue]:
        """修法一.5 (固定覆盖链问题分析 §11): 叙事-结构化字段一致性。

        top 假设为部件级局部故障且 confidence=high 时:
        - 若 score_breakdown.member_discrimination != present (判别证据缺失), 或
        - 结论/摘要叙事出现"部件待判/未唯一确定"类对冲措辞 (散文在给标签打补丁),
        报 ``label_narrative_mismatch`` —— API/benchmark 消费的是结构化字段,
        诚实必须落在字段上, 散文补丁救不了下游。
        """
        if not _rule_enabled(self.rules, "label_narrative_mismatch"):
            return []
        tops = context.get("top_hypotheses") or context.get("hypotheses") or []
        top = tops[0] if tops else None
        if not isinstance(top, dict):
            return []
        if top.get("confidence_level") != "high" or top.get("name") not in self._LOCAL_FAULT_HYPS:
            return []
        breakdown = top.get("score_breakdown") or {}
        discrimination_absent = breakdown.get("member_discrimination") == "absent"
        narrative = "\n".join(
            s.content_markdown or ""
            for s in sections
            if s.section_type in ("executive_summary", "conclusion")
        )
        hedged = any(p in narrative for p in self._HEDGING_PATTERNS)
        if not (discrimination_absent or hedged):
            return []
        reason = (
            "member_discrimination=absent（判别证据缺失）"
            if discrimination_absent
            else "结论叙事含部件待判/未唯一确定类对冲措辞"
        )
        return [
            ReportValidationIssue(
                issue_id=new_report_validation_issue_id(),
                rule_name="label_narrative_mismatch",
                severity=_rule_severity(self.rules, "label_narrative_mismatch", "high"),
                message=(
                    f"结构化置信为 high（{top.get('name')}）但{reason}——"
                    "结构化标签与证据/叙事不一致，下游消费者读到的是被制造的确定性。"
                ),
                suggested_fix="将 confidence 降为 medium 并置 member_undetermined，或补齐部件判别性证据后重评。",
                blocking_finalization=True,
            )
        ]

    # --- scores -----------------------------------------------------------------

    @staticmethod
    def _faithfulness_score(
        issues: list[ReportValidationIssue], claims: list[ReportClaim]
    ) -> float:
        if not claims:
            return 1.0
        penalty = 0.0
        for i in issues:
            if i.severity == "high":
                penalty += 0.15
            elif i.severity == "medium":
                penalty += 0.05
            else:
                penalty += 0.01
        return max(0.0, 1.0 - penalty)

    @staticmethod
    def _citation_coverage_score(claims: list[ReportClaim]) -> float:
        knowledge = [c for c in claims if c.claim_type == "knowledge_claim"]
        if not knowledge:
            return 1.0
        covered = [c for c in knowledge if c.linked_citation_ids or c.linked_rag_claim_ids]
        return len(covered) / len(knowledge)

    @staticmethod
    def _evidence_coverage_score(claims: list[ReportClaim]) -> float:
        evidence_required = [
            c
            for c in claims
            if c.claim_type
            in (
                "evidence_claim",
                "hypothesis_claim",
                "confidence_claim",
                "final_conclusion_claim",
            )
        ]
        if not evidence_required:
            return 1.0
        covered = [c for c in evidence_required if c.linked_evidence_ids]
        return len(covered) / len(evidence_required)

    def _confidence_language_score(
        self, claims: list[ReportClaim], issues: list[ReportValidationIssue]
    ) -> float:
        if not claims:
            return 1.0
        flagged_ids = {
            i.claim_id
            for i in issues
            if i.rule_name in ("overconfident_language", "forbidden_phrase", "probability_language_for_support_score")
        }
        flagged = [c for c in claims if c.claim_id in flagged_ids]
        return max(0.0, 1.0 - len(flagged) / max(1, len(claims)))
