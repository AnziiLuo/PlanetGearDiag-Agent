from __future__ import annotations

from typing import Any

from db.repositories.agent_message_repository import AgentMessageRepository
from db.repositories.agent_run_repository import AgentRunRepository
from db.repositories.analysis_result_repository import AnalysisResultRepository
from db.repositories.artifact_repository import ArtifactRepository
from db.repositories.asset_repository import AssetRepository
from db.repositories.citation_repository import CitationRepository
from db.repositories.contradiction_repository import ContradictionRepository
from db.repositories.evidence_graph_repository import EvidenceGraphRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.peak_table_repository import PeakTableRepository
from db.repositories.quality_report_repository import QualityReportRepository
from db.repositories.rag_claim_repository import RAGClaimRepository
from db.repositories.session_repository import SessionRepository
from db.repositories.signal_repository import SignalRepository
from db.repositories.theoretical_reference_repository import TheoreticalReferenceRepository
from db.repositories.tool_call_repository import ToolCallRepository


def _to_dict(item: Any) -> dict | None:
    if item is None:
        return None
    if hasattr(item, "model_dump"):
        return item.model_dump(mode="json")
    if isinstance(item, dict):
        return item
    return None


def _build_speed_reference_context(asset: dict | None, signals: list[dict | None], reference: dict | None) -> dict:
    ref_speed = (reference or {}).get("speed_reference") if isinstance(reference, dict) else None
    if isinstance(ref_speed, dict) and ref_speed.get("source") and ref_speed.get("source") != "missing":
        return {
            **ref_speed,
            "used_by_theoretical_reference": True,
            "display_source": "theoretical_reference",
        }

    for sig in signals:
        if not sig:
            continue
        nominal_speed = sig.get("nominal_speed")
        if nominal_speed:
            return {
                "nominal_speed": nominal_speed,
                "source": "signal",
                "source_path": "signals.metadata_json.nominal_speed",
                "signal_id": sig.get("signal_id"),
                "asset_id": sig.get("asset_id") or (asset or {}).get("asset_id"),
                "fallback_used": False,
                "warnings": ["Speed source inferred for report display; historical theoretical_reference did not record it."],
                "used_by_theoretical_reference": bool(reference),
                "display_source": "inferred_for_report_display",
            }

    gear_config = (asset or {}).get("gear_config") or {}
    asset_speed = gear_config.get("nominal_speed") if isinstance(gear_config, dict) else None
    if asset_speed:
        return {
            "nominal_speed": asset_speed,
            "source": "asset",
            "source_path": "assets.gear_config.nominal_speed",
            "signal_id": None,
            "asset_id": (asset or {}).get("asset_id"),
            "fallback_used": True,
            "warnings": ["Legacy asset-level nominal_speed fallback; speed should belong to signal metadata."],
            "used_by_theoretical_reference": bool(reference),
            "display_source": "legacy_asset_fallback",
        }

    return {
        "nominal_speed": None,
        "source": "missing",
        "source_path": None,
        "signal_id": None,
        "asset_id": (asset or {}).get("asset_id"),
        "fallback_used": False,
        "warnings": ["Nominal speed source is missing or was not recorded."],
        "used_by_theoretical_reference": False,
        "display_source": "missing",
    }


class ReportContextBuilder:
    """Aggregate session-wide artifacts into a single ReportContext dict."""

    def __init__(
        self,
        session_repo: SessionRepository,
        asset_repo: AssetRepository,
        signal_repo: SignalRepository,
        theoretical_reference_repo: TheoreticalReferenceRepository,
        quality_report_repo: QualityReportRepository,
        hypothesis_repo: HypothesisRepository,
        evidence_repo: EvidenceRepository,
        evidence_graph_repo: EvidenceGraphRepository,
        contradiction_repo: ContradictionRepository,
        rag_claim_repo: RAGClaimRepository,
        citation_repo: CitationRepository,
        artifact_repo: ArtifactRepository,
        agent_run_repo: AgentRunRepository,
        agent_message_repo: AgentMessageRepository,
        analysis_result_repo: AnalysisResultRepository,
        tool_call_repo: ToolCallRepository,
        peak_table_repo: PeakTableRepository,
    ) -> None:
        self.session_repo = session_repo
        self.asset_repo = asset_repo
        self.signal_repo = signal_repo
        self.theoretical_reference_repo = theoretical_reference_repo
        self.quality_report_repo = quality_report_repo
        self.hypothesis_repo = hypothesis_repo
        self.evidence_repo = evidence_repo
        self.evidence_graph_repo = evidence_graph_repo
        self.contradiction_repo = contradiction_repo
        self.rag_claim_repo = rag_claim_repo
        self.citation_repo = citation_repo
        self.artifact_repo = artifact_repo
        self.agent_run_repo = agent_run_repo
        self.agent_message_repo = agent_message_repo
        self.analysis_result_repo = analysis_result_repo
        self.tool_call_repo = tool_call_repo
        self.peak_table_repo = peak_table_repo

    def build(
        self,
        session_id: str,
        agent_run_id: str | None = None,
        report_type: str = "default_diagnosis_report",
    ) -> dict:
        session = self.session_repo.get(session_id)
        if session is None:
            raise ValueError(f"session {session_id} not found")

        asset = self.asset_repo.get(session.asset_id)
        signals = [
            s
            for sid in (session.signal_ids or [])
            for s in [self.signal_repo.get(sid)]
            if s is not None
        ]

        reference = self.theoretical_reference_repo.get_by_session(session_id)
        quality_reports = self.quality_report_repo.get_by_session(session_id)

        hypotheses = self.hypothesis_repo.list_by_session(session_id)
        _conf_rank = {"high": 3, "medium": 2, "low": 1, "unknown": 0}
        top_hypotheses = sorted(
            hypotheses,
            key=lambda h: (
                h.current_score,
                _conf_rank.get((h.confidence_level or "unknown").lower(), 0),
            ),
            reverse=True,
        )[:5]

        evidence = self.evidence_repo.list_by_session(session_id)
        evidence_by_id = {e.evidence_id: e for e in evidence}
        key_evidence = self._select_key_evidence(evidence_by_id, top_hypotheses)

        graph_edges = self.evidence_graph_repo.list_by_session(session_id)
        contradictions = self.contradiction_repo.list_by_session(session_id)

        rag_claims = self.rag_claim_repo.list_by_session(session_id)
        citations = self.citation_repo.list_by_session(session_id)

        artifacts = self.artifact_repo.list_by_session(session_id)
        tool_calls = self.tool_call_repo.list_by_session(session_id)
        peak_tables = self.peak_table_repo.list_by_session(session_id)

        agent_run = None
        agent_steps: list = []
        agent_messages: list = []
        if agent_run_id:
            agent_run = self.agent_run_repo.get(agent_run_id)
            agent_messages = self.agent_message_repo.list_by_run(agent_run_id)

        # 拉 analysis_results 用于 artifact ↔ skill ↔ evidence 反查
        analysis_results = self.analysis_result_repo.list_by_session(session_id)

        # 思路时间线: 把 LLM 在 PoC 模式产出的 thought/finding/hypothesis_update/finalize
        # 按 step_index 串起来. content 字段是 JSON 字符串, 这里 raw 传给下游 builder
        # 自己解析 (NarrativeRewriter 给 LLM 时也要 raw, 不能丢字段).
        reasoning_messages_by_type: dict[str, list[dict]] = {}
        for msg in agent_messages:
            md = _to_dict(msg) or {}
            reasoning_messages_by_type.setdefault(md.get("message_type", ""), []).append(md)

        # artifact ↔ evidence 关联: artifact.analysis_result_id → analysis_result.skill_name
        # → 同 skill 的 evidence_ids. 一张图绑到产出它的 skill 的所有 evidence.
        skill_to_evidence_ids: dict[str, list[str]] = {}
        for ev in evidence:
            skill_to_evidence_ids.setdefault(ev.method, []).append(ev.evidence_id)
        analysis_to_skill: dict[str, str] = {}
        for ar in analysis_results:
            ar_dict = _to_dict(ar) or {}
            if ar_dict.get("analysis_result_id"):
                analysis_to_skill[ar_dict["analysis_result_id"]] = ar_dict.get("skill_name", "")
        artifact_to_evidence_ids: dict[str, list[str]] = {}
        for art in artifacts:
            art_dict = _to_dict(art) or {}
            artifact_id = art_dict.get("artifact_id")
            if not artifact_id:
                continue
            skill = analysis_to_skill.get(art_dict.get("analysis_result_id", ""), "")
            if skill and skill in skill_to_evidence_ids:
                artifact_to_evidence_ids[artifact_id] = list(skill_to_evidence_ids[skill])

        asset_dict = _to_dict(asset)
        signal_dicts = [_to_dict(s) for s in signals]
        reference_dict = _to_dict(reference)
        speed_reference = _build_speed_reference_context(asset_dict, signal_dicts, reference_dict)

        # 方案 B (故障可解释性证据链.md §2.3): 按假设纵切的证据链视图 —— 复用本函数
        # 已取出的三张表列表, 零额外查询; 与前端 evidence-map 端点共用同一组装口径。
        from reasoning.hypothesis_evidence_map import assemble_hypothesis_evidence_map

        hypothesis_evidence_map = assemble_hypothesis_evidence_map(
            hypotheses=hypotheses,
            evidences=evidence,
            edges=graph_edges,
            session_id=session_id,
        )

        # SEVERITY 修复 (2026-07-15): hypotheses 表没有 severity 字段, conclusion/
        # executive_summary 从 leader.get("severity") 取值恒为 None → 报告 SEVERITY
        # 徽章恒 unknown (旧报告偶然靠 claim 文本粗体被 verdict 正则捞到)。报告生成期
        # 直接用确定性 severity_calibrator 计算, builder 以此为回退。
        from reasoning.severity_calibrator import calibrate_fault_severity

        auto_severity = calibrate_fault_severity(
            evidence,
            top_hypothesis=(top_hypotheses[0].name if top_hypotheses else None),
        )

        return {
            "report_type": report_type,
            "session": _to_dict(session),
            "asset": asset_dict,
            "signals": signal_dicts,
            "theoretical_reference": reference_dict,
            "speed_reference": speed_reference,
            "quality_reports": [_to_dict(q) for q in quality_reports],
            "hypotheses": [_to_dict(h) for h in hypotheses],
            "top_hypotheses": [_to_dict(h) for h in top_hypotheses],
            "hypothesis_evidence_map": hypothesis_evidence_map,
            "auto_severity": auto_severity,
            "evidence": [_to_dict(e) for e in evidence],
            "key_evidence": [_to_dict(e) for e in key_evidence],
            "evidence_graph_edges": [_to_dict(g) for g in graph_edges],
            "contradictions": [_to_dict(c) for c in contradictions],
            "rag_claims": [_to_dict(c) for c in rag_claims],
            "citations": [_to_dict(c) for c in citations],
            "artifacts": [_to_dict(a) for a in artifacts],
            "tool_calls": [_to_dict(t) for t in tool_calls],
            "peak_tables": [_to_dict(p) for p in peak_tables],
            "agent_run": _to_dict(agent_run),
            "agent_steps": [_to_dict(s) for s in agent_steps],
            "agent_messages": [_to_dict(m) for m in agent_messages],
            "reasoning_messages_by_type": reasoning_messages_by_type,
            "analysis_results": [_to_dict(ar) for ar in analysis_results],
            "artifact_to_evidence_ids": artifact_to_evidence_ids,
        }

    @staticmethod
    def _select_key_evidence(evidence_by_id: dict, top_hypotheses: list) -> list:
        linked_ids: set[str] = set()
        for hyp in top_hypotheses:
            for eid in (hyp.supporting_evidence_ids or []):
                linked_ids.add(eid)
            for eid in (hyp.contradicting_evidence_ids or []):
                linked_ids.add(eid)
        return [evidence_by_id[eid] for eid in linked_ids if eid in evidence_by_id]
