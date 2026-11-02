"""CriticAgent。

"反证 / 替代解释 / 过度解释"主动审查 Agent。
当前实现采用 deterministic 规则,后续可以接入 LLM Critic 作为补充。

职责
----
1. 把已有 ContradictionRecord 转成结构化的 CritiqueRecord。
2. 为 top-k 假设生成 alternative_causes。
3. 输出 overclaim_warnings(单证据高置信、变速 FFT 主证据等)。
4. 维护一个 in-memory ``CritiqueStore``,供 Orchestrator 读取。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from blackboard.critique_store import CritiqueStore
from core.ids import new_contradiction_id
from db.repositories.contradiction_repository import ContradictionRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.hypothesis_repository import HypothesisRepository
from reasoning.alternative_cause_generator import generate_alternatives
from reasoning.localization import Language, localize_system_payload, localize_system_text
from schemas.critique_schema import (
    AlternativeCause,
    ContradictionItem,
    CritiqueRecord,
    contradiction_record_to_item,
)
from schemas.hypothesis_schema import HypothesisState


class CriticAgent:
    """反证 / 替代解释 Agent。"""

    def __init__(self, db=None) -> None:
        self.db = db
        if db is not None:
            self.hypothesis_repo = HypothesisRepository(db)
            self.contradiction_repo = ContradictionRepository(db)
            self.evidence_repo = EvidenceRepository(db)
        else:
            self.hypothesis_repo = None
            self.contradiction_repo = None
            self.evidence_repo = None
        self.store = CritiqueStore()

    # ------------------------------------------------------------------
    # 阶段 1/2 占位接口:仍被 agent_runtime.AgentRuntime 调用
    # ------------------------------------------------------------------
    def placeholder(self) -> dict[str, str]:
        """保留阶段 1 的空实现入口,使 agent_runtime / 老调用方继续可用。"""
        return {"status": "stage4_critic_ready"}

    # ------------------------------------------------------------------
    # 主入口
    # ------------------------------------------------------------------
    def critique_hypothesis_board(self, session_id: str, language: Language = "zh") -> CritiqueRecord:
        """对整个 hypothesis_board 做一次反证审查,返回 CritiqueRecord。"""
        if self.hypothesis_repo is None:
            raise RuntimeError("CriticAgent.critique_hypothesis_board 需要在构造时传入 db")
        hypotheses = self.hypothesis_repo.list_by_session(session_id)
        contradictions = self.contradiction_repo.list_by_session(session_id)
        evidences = self.evidence_repo.list_by_session(session_id)

        items = self._convert_contradictions(contradictions)
        alternative_causes = self._generate_alternatives_for_top_k(hypotheses, evidences)
        overclaim = self._detect_overclaim(hypotheses)
        missing_context = self._detect_missing_context(hypotheses)

        record = CritiqueRecord(
            critique_id=new_contradiction_id().replace("CON_", "CRIT_", 1),
            session_id=session_id,
            target="hypothesis_board",
            target_id=None,
            contradictions=items,
            alternative_causes=alternative_causes,
            overclaim_warnings=overclaim,
            missing_context_warnings=missing_context,
            summary=self._build_summary(hypotheses, items, overclaim, language),
            created_at=datetime.now(timezone.utc),
        )
        record = CritiqueRecord.model_validate(localize_system_payload(record.model_dump(), language))
        self.store.add(record)
        return record

    def critique_hypothesis(self, session_id: str, hypothesis_id: str, language: Language = "zh") -> CritiqueRecord:
        """针对单个假设的反证审查。"""
        if self.hypothesis_repo is None:
            raise RuntimeError("CriticAgent.critique_hypothesis 需要在构造时传入 db")
        all_hyps = self.hypothesis_repo.list_by_session(session_id)
        target = next((item for item in all_hyps if item.hypothesis_id == hypothesis_id), None)
        if target is None:
            raise ValueError(f"hypothesis not found: {hypothesis_id}")
        evidences = self.evidence_repo.list_by_session(session_id)
        contradictions = [
            item
            for item in self.contradiction_repo.list_by_session(session_id)
            if item.hypothesis_id == hypothesis_id
        ]
        items = self._convert_contradictions(contradictions)
        alternatives = self._generate_alternatives_for_top_k([target], evidences)
        overclaim = self._detect_overclaim([target])
        missing_context = self._detect_missing_context([target])
        record = CritiqueRecord(
            critique_id=new_contradiction_id().replace("CON_", "CRIT_", 1),
            session_id=session_id,
            target="hypothesis",
            target_id=hypothesis_id,
            contradictions=items,
            alternative_causes=alternatives,
            overclaim_warnings=overclaim,
            missing_context_warnings=missing_context,
            summary=self._build_summary([target], items, overclaim, language),
            created_at=datetime.now(timezone.utc),
        )
        record = CritiqueRecord.model_validate(localize_system_payload(record.model_dump(), language))
        self.store.add(record)
        return record

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------
    @staticmethod
    def _convert_contradictions(records: list[Any]) -> list[ContradictionItem]:
        """把数据库里的 ContradictionRecord 适配为阶段 4 的 ContradictionItem。"""
        return [contradiction_record_to_item(record) for record in records]

    def _generate_alternatives_for_top_k(
        self,
        hypotheses: list[HypothesisState],
        evidences: list[Any],
        top_k: int = 3,
    ) -> list[AlternativeCause]:
        """为 top-k 假设生成替代解释。"""
        ranked = sorted(hypotheses, key=lambda item: item.current_score, reverse=True)[:top_k]
        causes: list[AlternativeCause] = []
        for hypothesis in ranked:
            for cause_name in generate_alternatives(hypothesis.name, evidences):
                category = self._categorize_alternative(cause_name)
                causes.append(
                    AlternativeCause(
                        cause_name=cause_name,
                        category=category,
                        plausibility=min(hypothesis.current_score * 0.6 + 0.1, 1.0),
                        supporting_evidence_ids=hypothesis.supporting_evidence_ids[:2],
                        reason=f"{hypothesis.name} 的 confusing factor",
                        suggested_checks=[],
                    )
                )
        return causes

    @staticmethod
    def _categorize_alternative(name: str) -> str:
        """简单分类替代解释的 category 字段。"""
        if "sensor" in name or "tach" in name:
            return "measurement_issue"
        if "load" in name:
            return "operating_condition"
        if "structural" in name or "external" in name or "carrier" in name:
            return "context_effect"
        if "fault" in name or "bearing" in name or "gear" in name:
            return "other_component_fault"
        return "unknown"

    @staticmethod
    def _detect_overclaim(hypotheses: list[HypothesisState]) -> list[str]:
        """检查是否存在"高置信但证据不足"的过度解释。"""
        warnings: list[str] = []
        for hyp in hypotheses:
            if hyp.confidence_level == "high" and len(hyp.supporting_evidence_ids) < 2:
                warnings.append(
                    f"{hyp.name} 当前 confidence=high 但仅有 {len(hyp.supporting_evidence_ids)} 条支持证据,需更多独立证据"
                )
            if hyp.current_score >= 0.6 and not hyp.supporting_evidence_ids:
                warnings.append(f"{hyp.name} 评分 {hyp.current_score:.2f} 但无支持证据")
        return warnings

    @staticmethod
    def _detect_missing_context(hypotheses: list[HypothesisState]) -> list[str]:
        """检查是否缺少关键上下文(转速参考、参考可靠性等)。"""
        warnings: list[str] = []
        for hyp in hypotheses[:3]:
            if "order-domain verification" in hyp.missing_evidence:
                warnings.append(f"{hyp.name} 缺少阶次域验证;若无 tachometer 需先补数据")
        return warnings

    @staticmethod
    def _build_summary(
        hypotheses: list[HypothesisState],
        contradictions: list[ContradictionItem],
        overclaim: list[str],
        language: Language = "zh",
    ) -> str:
        """生成简短的中文摘要,供 UI / 报告引用。"""
        if not hypotheses:
            return localize_system_text("无假设可审查。", language)
        top = sorted(hypotheses, key=lambda item: item.current_score, reverse=True)[0]
        parts = [
            f"当前最强假设: {top.name} (score={top.current_score:.2f}, confidence={top.confidence_level})。",
        ]
        if contradictions:
            parts.append(f"存在 {len(contradictions)} 条反证。")
        if overclaim:
            parts.append("检测到过度解释告警,需结合多证据/反证审查。")
        return " ".join(localize_system_text(part, language) for part in parts)
