from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from core.ids import new_report_id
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
from db.repositories.report_audit_repository import ReportAuditRepository
from db.repositories.report_claim_repository import ReportClaimRepository
from db.repositories.report_repository import ReportRepository
from db.repositories.report_section_repository import ReportSectionRepository
from db.repositories.report_validation_repository import ReportValidationRepository
from db.repositories.session_repository import SessionRepository
from db.repositories.signal_repository import SignalRepository
from db.repositories.theoretical_reference_repository import TheoreticalReferenceRepository
from db.repositories.tool_call_repository import ToolCallRepository
from report.citation_linker import CitationLinker
from report.evidence_linker import EvidenceLinker
from report.figure_inliner import FigureInliner
from report.narrative_rewriter import NarrativeRewriter
from report.report_claim_builder import ReportClaimBuilder
from report.report_context_builder import ReportContextBuilder
from report.report_outline_builder import ReportOutlineBuilder
from report.report_section_builder import ReportSectionBuilder
from report.report_validator import ReportValidator
from llm.base import LLMProvider
from schemas.report_claim_schema import ReportClaim
from schemas.report_schema import ReportCreateRequest, ReportRecord
from schemas.report_validation_schema import ReportValidationResult
from report.localization import localized_report, tr


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ReportAgent:
    """Build a ReportDraft, run validation, and persist all artefacts."""

    def __init__(
        self,
        db: Session,
        config: dict[str, Any] | None = None,
        *,
        llm: LLMProvider | None = None,
    ) -> None:
        self.db = db
        self.config = config or {}

        self.report_repo = ReportRepository(db)
        self.section_repo = ReportSectionRepository(db)
        self.claim_repo = ReportClaimRepository(db)
        self.validation_repo = ReportValidationRepository(db)
        self.audit_repo = ReportAuditRepository(db)

        self.context_builder = ReportContextBuilder(
            session_repo=SessionRepository(db),
            asset_repo=AssetRepository(db),
            signal_repo=SignalRepository(db),
            theoretical_reference_repo=TheoreticalReferenceRepository(db),
            quality_report_repo=QualityReportRepository(db),
            hypothesis_repo=HypothesisRepository(db),
            evidence_repo=EvidenceRepository(db),
            evidence_graph_repo=EvidenceGraphRepository(db),
            contradiction_repo=ContradictionRepository(db),
            rag_claim_repo=RAGClaimRepository(db),
            citation_repo=CitationRepository(db),
            artifact_repo=ArtifactRepository(db),
            agent_run_repo=AgentRunRepository(db),
            agent_message_repo=AgentMessageRepository(db),
            analysis_result_repo=AnalysisResultRepository(db),
            tool_call_repo=ToolCallRepository(db),
            peak_table_repo=PeakTableRepository(db),
        )
        self.outline_builder = ReportOutlineBuilder()
        self.section_builder = ReportSectionBuilder()
        self.claim_builder = ReportClaimBuilder()
        self.evidence_linker = EvidenceLinker()
        self.citation_linker = CitationLinker()
        self.report_validator = ReportValidator()
        # B 方案核心: LLM 重写重点 section + 按 evidence 关联穿插图.
        # llm=None 时 NarrativeRewriter 自动 no-op, 报告退化回 deterministic 旧路径.
        self.narrative_rewriter = NarrativeRewriter(llm=llm)
        self.figure_inliner = FigureInliner()

    @localized_report
    def generate_draft(self, request: ReportCreateRequest) -> dict[str, Any]:
        context = self.context_builder.build(
            session_id=request.session_id,
            agent_run_id=request.agent_run_id,
            report_type=request.report_type,
        )

        context["language"] = request.language
        context["user_instructions"] = request.user_instructions
        report = self._create_report_record(request, context)
        self.report_repo.create(report)
        self.audit_repo.log_event(
            event_type="report_draft_created",
            actor="user" if request.user_instructions else "system",
            report_id=report.report_id,
            payload={"report_type": request.report_type, "language": request.language},
        )

        sections = self.outline_builder.build_outline(
            report_id=report.report_id,
            report_type=request.report_type,
            language=request.language,
            include_appendix=request.include_appendix,
        )

        all_claims: list[ReportClaim] = []
        finalised_sections = []
        for section in sections:
            # 数据质量评估: 无 quality_reports 时整节省略 (2026-07-15) —— PoC 链
            # 不跑质量 skill, 常年渲染"未提供数据质量评估"占位, 无信息量;
            # 质量报告存在时该节照常生成。
            if section.section_type == "data_quality" and not (context.get("quality_reports") or []):
                continue
            claims = self.claim_builder.build_for_section(
                report_id=report.report_id,
                section_id=section.section_id,
                section_type=section.section_type,
                context=context,
            )
            claims = self.evidence_linker.link_claims(claims, context)
            claims = self.citation_linker.link_claims(claims, context)

            finalised_section = self.section_builder.build_section(section, context, claims)
            # B 方案: 5+ 个重点 section 走 LLM 重写为专家叙事; 其余保持 deterministic.
            # NarrativeRewriter 内部按 section_type 判断 + LLM 失败/幻觉自动降级.
            finalised_section = self.narrative_rewriter.rewrite(
                finalised_section, context, claims
            )
            finalised_sections.append(finalised_section)
            all_claims.extend(claims)

        # B 方案: 把 artifacts 按 evidence 关联穿插进 section.body, 替代旧的"图表附录尾插".
        # orphan_figures 是没挂上任何 section 的图, 由 controller 决定要不要末尾追加.
        finalised_sections, self._last_orphan_figures = self.figure_inliner.inline(
            finalised_sections, context
        )

        if finalised_sections:
            self.section_repo.create_many(finalised_sections)
        if all_claims:
            self.claim_repo.create_many(all_claims)

        validation = self.report_validator.validate(
            report=report,
            sections=finalised_sections,
            claims=all_claims,
            context=context,
            human_review_approved=False,
        )
        self.validation_repo.create(validation)
        # 修法六.3: 批量校验后回写 claim.validation_status, 不再长期停在 unchecked
        # (语义与 routes_report_claims 的单条 validate 端点一致: supported/unsupported)。
        self._writeback_claim_validation_status(all_claims, validation)

        report.section_ids = [s.section_id for s in finalised_sections]
        report.claim_ids = [c.claim_id for c in all_claims]
        report.validation_result_id = validation.validation_result_id
        if validation.status == "failed":
            report.status = "validation_failed"
        else:
            report.status = "pending_review"
        report.updated_at = _utcnow_naive()
        self.report_repo.update(report)

        self.audit_repo.log_event(
            event_type="report_validated",
            actor="system",
            report_id=report.report_id,
            payload={"status": validation.status, "issue_count": validation.issue_count},
        )

        return {
            "report": report,
            "sections": finalised_sections,
            "claims": all_claims,
            "validation": validation,
            "orphan_figures": getattr(self, "_last_orphan_figures", []),
        }

    def revalidate(
        self,
        report_id: str,
        human_review_approved: bool = False,
    ) -> ReportValidationResult:
        report = self.report_repo.get(report_id)
        if report is None:
            raise ValueError(f"report {report_id} not found")
        sections = self.section_repo.list_by_report(report_id)
        claims = self.claim_repo.list_by_report(report_id)
        context = self.context_builder.build(
            session_id=report.session_id,
            agent_run_id=report.agent_run_id,
            report_type=report.report_type,
        )
        validation = self.report_validator.validate(
            report=report,
            sections=sections,
            claims=claims,
            context=context,
            human_review_approved=human_review_approved,
        )
        self.validation_repo.create(validation)
        self._writeback_claim_validation_status(claims, validation)
        report.validation_result_id = validation.validation_result_id
        if validation.status == "failed":
            report.status = "validation_failed"
        elif report.status not in ("approved", "exported", "finalized"):
            report.status = "pending_review"
        report.updated_at = _utcnow_naive()
        self.report_repo.update(report)
        self.audit_repo.log_event(
            event_type="report_revalidated",
            report_id=report.report_id,
            payload={"status": validation.status, "issue_count": validation.issue_count},
        )
        return validation

    def _writeback_claim_validation_status(self, claims, validation) -> None:
        """修法六.3: 按校验结果回写每条 claim 的 validation_status/messages。"""
        issue_claim_ids = {i.claim_id for i in validation.issues if i.claim_id}
        for claim in claims:
            new_status = "unsupported" if claim.claim_id in issue_claim_ids else "supported"
            messages = [i.message for i in validation.issues if i.claim_id == claim.claim_id]
            if claim.validation_status == new_status and claim.validation_messages == messages:
                continue
            claim.validation_status = new_status
            claim.validation_messages = messages
            claim.updated_at = _utcnow_naive()
            self.claim_repo.update(claim)

    def _create_report_record(
        self, request: ReportCreateRequest, context: dict[str, Any]
    ) -> ReportRecord:
        title = self._make_title(request, context)
        return ReportRecord(
            report_id=new_report_id(),
            session_id=request.session_id,
            agent_run_id=request.agent_run_id,
            report_type=request.report_type,
            template_name=request.template_name or request.report_type,
            title=title,
            status="draft",
            language=request.language,
            version=1,
            parent_report_id=None,
            section_ids=[],
            claim_ids=[],
            export_ids=[],
            validation_result_id=None,
            review_id=None,
            created_at=_utcnow_naive(),
        )

    @staticmethod
    def _make_title(request: ReportCreateRequest, context: dict[str, Any]) -> str:
        asset = context.get("asset") or {}
        asset_name = asset.get("asset_name") or tr("未知设备")
        prefix = "诊断报告" if request.language == "zh" else "Diagnostic Report"
        return f"{prefix} - {asset_name} - {request.session_id}"
