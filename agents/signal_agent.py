"""所有 skill 的统一执行入口。

调用顺序（与规划文档 §11 对应）：
1. 创建 ``ToolCallRecord``（``status=running``）记录 ``diagnostic_question`` —— 这一步
   即使后续抛异常也会留下审计痕迹；
2. 构造 ``SkillExecutionContext``，把所需的 repository 注入 skill；
3. 调用 ``skill.run``；产出的 ``EvidenceObject`` 全部写入仓储；
4. 把 tool_call_id + evidence_ids append 到 BlackboardState，并触发 hypothesis 更新；
5. 失败时调 ``mark_failed`` 标记 ToolCallRecord，不吞异常 —— 由路由层向上抛 HTTP 错误。

阶段 2/3 之后会通过 PlannerAgent / ToolSelectionAgent 选择 skill；本类**不变**，
只是被外部包装一层即可，所以阶段 1 的执行约定是后续所有 agent 的基石。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from blackboard.state_manager import BlackboardStateManager
from core.array_stripper import strip_large_arrays
from data.storage.local_store import LocalObjectStore
from agents.hypothesis_agent import HypothesisAgent
from db.repositories.analysis_result_repository import AnalysisResultRepository
from db.repositories.asset_repository import AssetRepository
from db.repositories.artifact_repository import ArtifactRepository
from db.repositories.blackboard_repository import BlackboardRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.peak_table_repository import PeakTableRepository
from db.repositories.quality_report_repository import QualityReportRepository
from db.repositories.segment_repository import SegmentRepository
from db.repositories.session_repository import SessionRepository
from db.repositories.signal_repository import SignalRepository
from db.repositories.tachometer_repository import TachometerRepository
from db.repositories.theoretical_reference_repository import TheoreticalReferenceRepository
from db.repositories.tool_call_repository import ToolCallRepository
from skills.base_skill import SkillExecutionContext
from skills.registry import SkillRegistry
from schemas.skill_schema import SkillRunResponse
from core.ids import new_tool_call_id


class SignalAgent:
    def __init__(self, db: Session, registry: SkillRegistry, object_store: LocalObjectStore | None = None):
        self.db = db
        self.registry = registry
        self.tool_calls = ToolCallRepository(db)
        self.evidence_repo = EvidenceRepository(db)
        self.session_repo = SessionRepository(db)
        self.signal_repo = SignalRepository(db)
        self.asset_repo = AssetRepository(db)
        self.reference_repo = TheoreticalReferenceRepository(db)
        self.quality_repo = QualityReportRepository(db)
        self.segment_repo = SegmentRepository(db)
        self.tachometer_repo = TachometerRepository(db)
        self.analysis_repo = AnalysisResultRepository(db)
        self.peak_table_repo = PeakTableRepository(db)
        self.artifact_repo = ArtifactRepository(db)
        self.blackboard_manager = BlackboardStateManager(BlackboardRepository(db))
        self.hypothesis_agent = HypothesisAgent(db)
        self.object_store = object_store
        # RAGFactory 是大型 DI container, 装配 RetrievalPipeline + NotebookLM backend
        # 都不便宜 (需要 _ensure_consent 读 yaml). 99% 的 skill 调用不走 RAG, 所以
        # lazy 化: 第一次访问 self.rag_factory 时才构造, 失败 (consent=false /
        # NotebookLM 未配置 / Node 缺失) 时设 None, 下游 skill 收到 None 自动转
        # rag_disabled evidence, 不冒泡.
        self._rag_factory = None
        self._rag_factory_init_attempted = False

    def run_skill(
        self,
        session_id: str,
        skill_name: str,
        diagnostic_question: str,
        parameters: dict[str, object],
    ) -> SkillRunResponse:
        session = self.session_repo.get(session_id)
        if session is None:
            raise ValueError(f"session not found: {session_id}")

        skill = self.registry.get(skill_name)
        if skill is None:
            raise ValueError(f"skill not found: {skill_name}")

        tool_call_id = new_tool_call_id()
        self.tool_calls.create_running(
            tool_call_id=tool_call_id,
            session_id=session_id,
            skill_name=skill_name,
            diagnostic_question=diagnostic_question,
            parameters=parameters,
        )
        try:
            context = SkillExecutionContext(
                session_id=session.session_id,
                asset_id=session.asset_id,
                signal_ids=session.signal_ids,
                repositories={
                    "signal_repository": self.signal_repo,
                    "asset_repository": self.asset_repo,
                    "theoretical_reference_repository": self.reference_repo,
                    "quality_report_repository": self.quality_repo,
                    "segment_repository": self.segment_repo,
                    "tachometer_repository": self.tachometer_repo,
                    "object_store": self.object_store,
                    # RAG skill 用: lazy property 首次访问时构造 RAGFactory(db),
                    # 失败时返回 None, NotebookLMChatSkill 收到 None 转 rag_disabled.
                    "rag_factory": self._lazy_rag_factory(),
                },
            )
            result = skill.run(context=context, parameters=parameters)
            if result.peak_table is not None:
                self.peak_table_repo.upsert(result.peak_table)
            if result.analysis_result is not None:
                self.analysis_repo.upsert(result.analysis_result)
            if result.artifacts:
                self.artifact_repo.create_many(result.artifacts)
            evidences = self.evidence_repo.create_many(result.evidences)
            evidence_ids = [e.evidence_id for e in evidences]
            # P0: 把 result.output 里的大数组 (envelope_signal / spectrum series 等)
            # 剥离到 artifacts/_tool_outputs/{tool_call_id}.npz, 替换为 URI + 摘要;
            # 否则 ToolCallRepository.mark_success 会把 1.2M 点数组塞进 SQLite TEXT,
            # 实测能让单行 45 MB / DB 文件 651 MB. 下游 (ReportContextBuilder /
            # AgenticController / hypothesis_agent) 不实际读 output 内容, 都是 dump
            # 元数据, 所以剥离无副作用.
            stripped_output = strip_large_arrays(
                result.output,
                tool_call_id=tool_call_id,
                object_store=self.object_store,
            )
            self.tool_calls.mark_success(tool_call_id, stripped_output)
            self.blackboard_manager.append_tool_and_evidence(
                session_id=session_id,
                tool_call_id=tool_call_id,
                evidence_ids=evidence_ids,
            )
            # B3: speed_refiner 的 δ 提升到 blackboard, 供后续所有参照生成消费
            # (只认 top-level 键 —— spectral_recon 嵌套输出的粗估不覆盖精修值)。
            refined = stripped_output.get("refined_speed_scale") if isinstance(stripped_output, dict) else None
            if isinstance(refined, (int, float)) and refined > 0:
                self.blackboard_manager.update_reference_refinement(
                    session_id=session_id,
                    refined_speed_scale=float(refined),
                    source=skill_name,
                )
            if evidence_ids:
                self.hypothesis_agent.update_from_new_evidence(session_id=session_id, evidence_ids=evidence_ids)
            return SkillRunResponse(
                tool_call_id=tool_call_id,
                status="success",
                output=stripped_output,
                evidence_ids=evidence_ids,
            )
        except Exception as exc:
            self.tool_calls.mark_failed(tool_call_id, str(exc))
            raise

    def _lazy_rag_factory(self):
        """首次访问时构造 ``RAGFactory(self.db)``; 失败设 None.

        RAGFactory.__init__ 会触发 ``build_backend(rag.yaml.backend.type)`` →
        如果是 notebooklm, 会进一步 ``_ensure_consent(notebooklm.yaml)``. 任意一步
        失败 (consent=false / yaml 缺失 / Node 不可用 / Notebook id 失效) 都
        catch 转 None, 让 RAG skill 走 rag_disabled 分支返回降级 evidence,
        不阻塞其它 deterministic skill.
        """
        if self._rag_factory is not None or self._rag_factory_init_attempted:
            return self._rag_factory
        self._rag_factory_init_attempted = True
        try:
            from rag.factory import RAGFactory
            self._rag_factory = RAGFactory(self.db)
        except Exception:  # noqa: BLE001
            self._rag_factory = None
        return self._rag_factory
