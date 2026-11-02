from __future__ import annotations

from report.localization import localized_report, tr
from reasoning.localization import localize_system_payload

from datetime import datetime, timezone
from typing import Any

from core.ids import new_report_claim_id
from report._reasoning_utils import (
    action_label,
    bare_ev_refs,
    collect_react_messages,
    msg_payload,
    msg_step,
    summarize_thought,
)
from schemas.report_claim_schema import ReportClaim


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


HIGH_RISK_KEYWORDS = ["停机", "更换", "维修工单", "降载", "shutdown", "replace"]


class ReportClaimBuilder:
    """Builds ReportClaim objects from the structured ReportContext.

    Claim builders are deterministic — they do not call an LLM. Each builder
    method returns a list of ReportClaim seeds for a single section. Linker /
    validator stages refine them later.
    """

    @localized_report
    def build_for_section(
        self,
        report_id: str,
        section_id: str,
        section_type: str,
        context: dict[str, Any],
    ) -> list[ReportClaim]:
        context = localize_system_payload(context, context.get("language", "zh"))
        builder = getattr(self, f"build_{section_type}_claims", None)
        if builder is None:
            return []
        return builder(report_id, section_id, context)

    # --- per-section builders ----------------------------------------------------

    def build_data_quality_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        claims: list[ReportClaim] = []
        for qr in context.get("quality_reports", []):
            if not qr:
                continue
            overall = qr.get("overall_quality")
            signal_id = qr.get("signal_id")
            text = tr('信号 {_0} 的整体数据质量评估为 {_1}。').format(_0=(signal_id), _1=(overall))
            claims.append(
                self._claim(
                    report_id=report_id,
                    section_id=section_id,
                    claim_type="data_quality_claim",
                    claim_text=text,
                    claim_strength="observation",
                )
            )
        return claims

    def build_asset_and_context_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        asset = context.get("asset")
        if not asset:
            return []
        gearbox_type = asset.get("gearbox_type", tr('未知'))
        text = tr('设备类型为 {_0}；构型描述见上下文。').format(_0=(gearbox_type))
        return [
            self._claim(
                report_id=report_id,
                section_id=section_id,
                claim_type="context_claim",
                claim_text=text,
                claim_strength="observation",
            )
        ]

    def build_theoretical_reference_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        reference = context.get("theoretical_reference")
        if not reference:
            return []
        reliability = reference.get("reliability", "unknown")
        speed_ref = context.get("speed_reference") or reference.get("speed_reference") or {}
        source = speed_ref.get("source") if isinstance(speed_ref, dict) else None
        source_path = speed_ref.get("source_path") if isinstance(speed_ref, dict) else None
        if source == "signal":
            text = tr('理论频率与阶次参考可靠性等级为 {_0}；本次名义转速来源为 signal 级元数据 {_1}。').format(_0=(reliability), _1=(source_path or 'signals.metadata_json.nominal_speed'))
        elif source == "asset":
            text = tr('理论频率与阶次参考可靠性等级为 {_0}；名义转速来自旧资产字段 {_1}，建议迁移到 signal 元数据。').format(_0=(reliability), _1=(source_path or 'assets.gear_config.nominal_speed'))
        else:
            text = tr('理论频率与阶次参考可靠性等级为 {_0}；名义转速来源未记录。').format(_0=(reliability))
        return [
            self._claim(
                report_id=report_id,
                section_id=section_id,
                claim_type="context_claim",
                claim_text=text,
                claim_strength="observation",
            )
        ]

    def build_key_evidence_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        claims: list[ReportClaim] = []
        for ev in context.get("key_evidence", []):
            if not ev:
                continue
            ev_type = ev.get("evidence_type", "evidence")
            method = ev.get("method", "method")
            observed = ev.get("observed") or {}
            if isinstance(observed, dict) and observed.get("matched_count") is not None and observed.get("unique_reference_count") is not None:
                text = (
                    tr('基于 {_0} 的证据 {_1}（类型：{_2}）：候选峰命中数 {_3}，按理论参考聚合后命中 {_4} 个独立参考。').format(_0=(method), _1=(ev.get('evidence_id', '')), _2=(ev_type), _3=(observed.get('matched_count')), _4=(observed.get('unique_reference_count')))
                )
            elif isinstance(observed, dict) and observed.get("evidence_quality") in {"weak", "candidate"}:
                text = (
                    tr('基于 {_0} 的证据 {_1}（类型：{_2}）：证据质量为 {_3}，应按候选边带或疑似调制解读。').format(_0=(method), _1=(ev.get('evidence_id', '')), _2=(ev_type), _3=(observed.get('evidence_quality')))
                )
            else:
                text = tr('基于 {_0} 的证据 {_1}（类型：{_2}）。').format(_0=(method), _1=(ev.get('evidence_id', '')), _2=(ev_type))
            claims.append(
                self._claim(
                    report_id=report_id,
                    section_id=section_id,
                    claim_type="evidence_claim",
                    claim_text=text,
                    claim_strength="observation",
                    linked_evidence_ids=[ev.get("evidence_id")] if ev.get("evidence_id") else [],
                )
            )
        return claims

    def build_hypothesis_assessment_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        claims: list[ReportClaim] = []
        for hyp in context.get("top_hypotheses", []):
            if not hyp:
                continue
            display_name = hyp.get("name") or hyp.get("description", tr('假设'))
            confidence_level = hyp.get("confidence_level", "unknown")
            score = float(hyp.get("current_score", 0.0))
            text = (
                tr('当前证据对“{_0}”的支持等级为 {_1}，支持分数为 {_2:.2f}。').format(_0=(display_name), _1=(confidence_level), _2=(score))
            )
            evidence_ids = list(hyp.get("supporting_evidence_ids", []) or [])
            claims.append(
                self._claim(
                    report_id=report_id,
                    section_id=section_id,
                    claim_type="hypothesis_claim",
                    claim_text=text,
                    claim_strength=self._strength_from_confidence(confidence_level),
                    related_hypothesis_ids=[hyp.get("hypothesis_id")] if hyp.get("hypothesis_id") else [],
                    linked_evidence_ids=evidence_ids,
                    confidence_level=confidence_level,
                    support_score=score,
                )
            )
        return claims

    def build_critique_and_alternatives_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        claims: list[ReportClaim] = []
        for ctr in context.get("contradictions", []):
            if not ctr:
                continue
            text = tr('反证规则 {_0}：{_1}').format(_0=(ctr.get('rule_name', '')), _1=(ctr.get('message', '')))
            claims.append(
                self._claim(
                    report_id=report_id,
                    section_id=section_id,
                    claim_type="limitation_claim",
                    claim_text=text,
                    claim_strength="refutation",
                    linked_evidence_ids=[ctr.get("evidence_id")] if ctr.get("evidence_id") else [],
                    related_hypothesis_ids=[ctr.get("hypothesis_id")] if ctr.get("hypothesis_id") else [],
                )
            )
        for hyp in context.get("top_hypotheses", []) or []:
            if not hyp:
                continue
            for alt in hyp.get("alternative_explanations", []) or []:
                claims.append(
                    self._claim(
                        report_id=report_id,
                        section_id=section_id,
                        claim_type="limitation_claim",
                        claim_text=tr('替代解释：{_0}').format(_0=(alt)),
                        claim_strength="limitation",
                        related_hypothesis_ids=[hyp.get("hypothesis_id")] if hyp.get("hypothesis_id") else [],
                    )
                )
        return claims

    def build_knowledge_grounding_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        claims: list[ReportClaim] = []
        for rag in context.get("rag_claims", []) or []:
            if not rag:
                continue
            text = rag.get("claim_text", "")
            citation_ids = self._citations_for_rag(rag.get("rag_claim_id"), context)
            claims.append(
                self._claim(
                    report_id=report_id,
                    section_id=section_id,
                    claim_type="knowledge_claim",
                    claim_text=text,
                    claim_strength="moderate_support",
                    linked_rag_claim_ids=[rag.get("rag_claim_id")] if rag.get("rag_claim_id") else [],
                    linked_citation_ids=citation_ids,
                )
            )
        return claims

    def build_conclusion_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        top = context.get("top_hypotheses", []) or []
        if not top:
            return []
        leader = top[0]
        if not leader:
            return []
        display_name = leader.get("name") or leader.get("description", tr('首要假设'))
        confidence_level = leader.get("confidence_level", "unknown")
        score = float(leader.get("current_score", 0.0))
        text = (
            tr('综合证据，当前最可能的解释为“{_0}”，置信等级 {_1}，支持分数 {_2:.2f}；该结论需结合现场复核确认。').format(_0=(display_name), _1=(confidence_level), _2=(score))
        )
        return [
            self._claim(
                report_id=report_id,
                section_id=section_id,
                claim_type="final_conclusion_claim",
                claim_text=text,
                claim_strength=self._strength_from_confidence(confidence_level),
                related_hypothesis_ids=[leader.get("hypothesis_id")] if leader.get("hypothesis_id") else [],
                linked_evidence_ids=list(leader.get("supporting_evidence_ids", []) or []),
                confidence_level=confidence_level,
                support_score=score,
            )
        ]

    def build_recommendations_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        claims: list[ReportClaim] = []
        # default analysis recommendation
        claims.append(
            self._claim(
                report_id=report_id,
                section_id=section_id,
                claim_type="recommendation_claim",
                claim_text=tr('补充转速/键相信号，并对疑似工况重复采集多组数据。'),
                claim_strength="recommendation",
                recommendation_level="level1_analysis",
            )
        )
        # inspection recommendation if any high-confidence hypothesis exists
        top = context.get("top_hypotheses", []) or []
        leader = top[0] if top else None
        if leader and leader.get("confidence_level") in ("medium", "medium_to_high", "high"):
            claims.append(
                self._claim(
                    report_id=report_id,
                    section_id=section_id,
                    claim_type="recommendation_claim",
                    claim_text=tr('对疑似部件进行内窥/润滑油颗粒检查，并安排重点复测。'),
                    claim_strength="recommendation",
                    recommendation_level="level2_inspection",
                )
            )
        return claims

    def build_limitations_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        claims: list[ReportClaim] = [
            self._claim(
                report_id=report_id,
                section_id=section_id,
                claim_type="limitation_claim",
                claim_text=tr('本报告仅为辅助诊断结果，应与现场专家判断结合使用。'),
                claim_strength="limitation",
            )
        ]
        for hyp in context.get("top_hypotheses", []) or []:
            for missing in hyp.get("missing_evidence", []) or []:
                claims.append(
                    self._claim(
                        report_id=report_id,
                        section_id=section_id,
                        claim_type="limitation_claim",
                        claim_text=tr('缺失证据：{_0}').format(_0=(missing)),
                        claim_strength="limitation",
                        related_hypothesis_ids=[hyp.get("hypothesis_id")] if hyp.get("hypothesis_id") else [],
                    )
                )
        return claims

    def build_reasoning_timeline_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        """从 agent_messages 抽 LLM 思路时间线 (PoC 模式产出).

        有 react_* 消息 (ReAct 实录) 时: 以 react_ 消息为主干, 按 step_index 合并
        同 step 的 finding / hypothesis_update / finalize, 每步产出一条"决策节点"
        摘要 claim (claim_type=reasoning_trace)。完整 thought 原文不进 claim
        (claim_text 会被 confidence_language_guard / recommendation_guard /
        citation_linker 扫描, 原始措辞会误触发告警或误升建议等级), 由
        SectionBuilder.build_reasoning_timeline 直接从 context 渲染完整记录。

        无 react_* 消息时保留旧行为: 每条 finding / hypothesis_update / finalize
        生成一条简略 claim, 按 step_index 串成 markdown。
        """
        msgs_by_type = context.get("reasoning_messages_by_type") or {}
        react_msgs = collect_react_messages(msgs_by_type)
        if react_msgs:
            return self._build_decision_node_claims(
                report_id=report_id,
                section_id=section_id,
                msgs_by_type=msgs_by_type,
                react_msgs=react_msgs,
            )
        claims: list[ReportClaim] = []
        for mtype in ("finding", "hypothesis_update", "finalize"):
            for msg in msgs_by_type.get(mtype, []) or []:
                claims.append(
                    self._legacy_trace_claim(
                        report_id, section_id, mtype, msg_step(msg), msg_payload(msg)
                    )
                )
        return claims

    def _build_decision_node_claims(
        self,
        *,
        report_id: str,
        section_id: str,
        msgs_by_type: dict[str, Any],
        react_msgs: list[dict[str, Any]],
    ) -> list[ReportClaim]:
        by_step: dict[str, dict[int, list[dict[str, Any]]]] = {}
        for mtype in ("finding", "hypothesis_update", "finalize"):
            grouped: dict[int, list[dict[str, Any]]] = {}
            for msg in msgs_by_type.get(mtype, []) or []:
                grouped.setdefault(msg_step(msg), []).append(msg_payload(msg))
            by_step[mtype] = grouped

        claims: list[ReportClaim] = []
        consumed: set[tuple[str, int]] = set()
        for msg in react_msgs:
            step = msg_step(msg)
            payload = msg_payload(msg)
            status = str(payload.get("observation_status") or "?")
            parts = [tr('[step {_0}] 动作 {_1} → {_2}').format(_0=(step), _1=(action_label(payload, msg)), _2=(status))]
            summary = summarize_thought(str(payload.get("thought") or ""))
            if summary:
                parts.append(tr('决策依据: {_0}').format(_0=(summary)))
            evidence_ids: list[str] = []
            finding_texts: list[str] = []
            for fp in by_step["finding"].get(step, []):
                consumed.add(("finding", step))
                text = bare_ev_refs(str(fp.get("text") or "").strip())
                if text:
                    finding_texts.append(text)
                evidence_ids.extend(e for e in (fp.get("evidence_ids") or []) if e)
            if finding_texts:
                parts.append(tr('形成发现: ') + " / ".join(finding_texts))
            hyp_parts: list[str] = []
            for hp in by_step["hypothesis_update"].get(step, []):
                consumed.add(("hypothesis_update", step))
                name = hp.get("name") or "?"
                delta = hp.get("delta", 0)
                reason = bare_ev_refs(str(hp.get("reason") or "").strip())
                if isinstance(delta, (int, float)):
                    hyp_parts.append(f"{name} (delta={delta:+.2f}): {reason}")
                else:
                    hyp_parts.append(f"{name}: {reason}")
                evidence_ids.extend(e for e in (hp.get("evidence_ids") or []) if e)
            if hyp_parts:
                parts.append(tr('假设调整: ') + "; ".join(hyp_parts))
            for fz in by_step["finalize"].get(step, []):
                consumed.add(("finalize", step))
                parts.append(
                    tr('收敛诊断: top={}, severity={}, confidence={}').format(
                        fz.get("top_hypothesis") or "?",
                        fz.get("severity") or "?",
                        fz.get("confidence") or "?",
                    )
                )
                evidence_ids.extend(e for e in (fz.get("supporting_evidence_ids") or []) if e)
            claims.append(
                self._claim(
                    report_id=report_id,
                    section_id=section_id,
                    claim_type="reasoning_trace",
                    claim_text="\n".join(parts),
                    claim_strength="observation",
                    linked_evidence_ids=list(dict.fromkeys(evidence_ids)),
                )
            )
        # 防御: step 与任何 react_ 消息都对不上的 finding/hyp/finalize 按旧格式补充
        for mtype, grouped in by_step.items():
            for step, payloads in grouped.items():
                if (mtype, step) in consumed:
                    continue
                for payload in payloads:
                    claims.append(
                        self._legacy_trace_claim(report_id, section_id, mtype, step, payload)
                    )
        return claims

    def _legacy_trace_claim(
        self,
        report_id: str,
        section_id: str,
        mtype: str,
        step_index: int,
        payload: dict[str, Any],
    ) -> ReportClaim:
        if mtype == "finding":
            text = (payload.get("text") or "").strip()
            evidence_ids = list(filter(None, payload.get("evidence_ids") or []))
            claim_text = tr('[step {_0}] 发现: {_1}').format(_0=(step_index), _1=(text)) if text else tr('[step {_0}] 发现: (空 finding)').format(_0=(step_index))
        elif mtype == "hypothesis_update":
            name = payload.get("name") or "?"
            delta = payload.get("delta", 0)
            reason = (payload.get("reason") or "").strip()
            evidence_ids = list(filter(None, payload.get("evidence_ids") or []))
            if isinstance(delta, (int, float)):
                claim_text = tr('[step {_0}] 调整假设 **{_1}** (delta={_2:+.2f}): {_3}').format(_0=(step_index), _1=(name), _2=(delta), _3=(reason))
            else:
                claim_text = tr('[step {_0}] 调整假设 {_1}: {_2}').format(_0=(step_index), _1=(name), _2=(reason))
        else:
            top = payload.get("top_hypothesis") or "?"
            severity = payload.get("severity") or "?"
            confidence = payload.get("confidence") or "?"
            reasoning = (payload.get("reasoning") or "").strip()
            evidence_ids = list(filter(None, payload.get("supporting_evidence_ids") or []))
            claim_text = (
                tr('[step {_0}] 收敛诊断: top={_1}, severity={_2}, confidence={_3}. 推理: {_4}').format(_0=(step_index), _1=(top), _2=(severity), _3=(confidence), _4=(reasoning))
            )
        return self._claim(
            report_id=report_id,
            section_id=section_id,
            claim_type="reasoning_trace",
            claim_text=claim_text,
            claim_strength="observation",
            linked_evidence_ids=evidence_ids,
        )

    def build_executive_summary_claims(
        self, report_id: str, section_id: str, context: dict[str, Any]
    ) -> list[ReportClaim]:
        return self.build_conclusion_claims(report_id, section_id, context)

    # --- helpers ----------------------------------------------------------------

    @staticmethod
    def _strength_from_confidence(level: str | None) -> str:
        mapping = {
            "very_low": "weak_support",
            "low": "weak_support",
            "low_to_medium": "moderate_support",
            "medium": "moderate_support",
            "medium_to_high": "strong_support",
            "high": "strong_support",
        }
        if not level:
            return "observation"
        return mapping.get(level, "observation")

    @staticmethod
    def _citations_for_rag(rag_claim_id: str | None, context: dict[str, Any]) -> list[str]:
        if not rag_claim_id:
            return []
        result: list[str] = []
        for cit in context.get("citations", []) or []:
            if cit and cit.get("rag_claim_id") == rag_claim_id:
                cid = cit.get("citation_id")
                if cid:
                    result.append(cid)
        return result

    @staticmethod
    def _claim(
        *,
        report_id: str,
        section_id: str,
        claim_type: str,
        claim_text: str,
        claim_strength: str = "observation",
        related_hypothesis_ids: list[str] | None = None,
        linked_evidence_ids: list[str] | None = None,
        linked_tool_call_ids: list[str] | None = None,
        linked_rag_claim_ids: list[str] | None = None,
        linked_citation_ids: list[str] | None = None,
        linked_artifact_ids: list[str] | None = None,
        confidence_level: str | None = None,
        support_score: float | None = None,
        recommendation_level: str | None = None,
    ) -> ReportClaim:
        return ReportClaim(
            claim_id=new_report_claim_id(),
            report_id=report_id,
            section_id=section_id,
            claim_type=claim_type,  # type: ignore[arg-type]
            claim_text=claim_text,
            claim_strength=claim_strength,  # type: ignore[arg-type]
            related_hypothesis_ids=list(filter(None, related_hypothesis_ids or [])),
            linked_evidence_ids=list(filter(None, linked_evidence_ids or [])),
            linked_tool_call_ids=list(filter(None, linked_tool_call_ids or [])),
            linked_rag_claim_ids=list(filter(None, linked_rag_claim_ids or [])),
            linked_citation_ids=list(filter(None, linked_citation_ids or [])),
            linked_artifact_ids=list(filter(None, linked_artifact_ids or [])),
            confidence_level=confidence_level,
            support_score=support_score,
            recommendation_level=recommendation_level,  # type: ignore[arg-type]
            validation_status="unchecked",
            created_at=_utcnow_naive(),
        )
