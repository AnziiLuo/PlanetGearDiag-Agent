"""阶段 2 skill：``StationarityCheckSkill``。

把 ``dsp.stationarity.compute_stationarity`` 包装成 skill，并产生
``stationarity_quality`` evidence。

要点：
- ``stationary`` 不代表健康，``non_stationary`` 也不代表故障；
- 推荐分析域只是 *提示*，最终选择仍由 PlannerAgent 决定。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from data.preprocessing.signal_reader import SignalReader
from dsp.stationarity import compute_stationarity
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class StationarityCheckSkill(BaseSkill):
    action_card = SkillActionCard(
        name="stationarity_check",
        description="Estimate stationarity level from RMS variation across windows.",
        diagnostic_intents=["check_stationarity"],
        evidence_targets=["stationarity_quality"],
        required_inputs=["signal_id", "window_sec"],
        outputs=["stationarity"],
        does_not_prove=["gear_fault", "speed_stability"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        # I1 (PoC改进建议): 顶层 signal_id 与 signal_selection.signal_id 都接受, 缺失给可读错误。
        signal_id = parameters.get("signal_id") or (parameters.get("signal_selection") or {}).get("signal_id")
        if not signal_id:
            raise ValueError("signal_id is required (top-level or inside signal_selection)")
        signal = context.repositories["signal_repository"].get(str(signal_id))
        window_sec = float(parameters.get("window_sec", 1.0))
        # 读取整段数据；阶段 2 不需要 chunk 处理，阶段 3+ 长信号会切换到 chunk_reader
        data = SignalReader(context.repositories["object_store"]).read(signal.file_uri)
        metrics = compute_stationarity(data, signal.sampling_rate_hz, window_sec=window_sec)

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="stationarity_quality",
            method=self.action_card.name,
            confidence_hint=0.85,
            observed=metrics,
            supports=[EvidenceSupport(hypothesis="stationarity_assessed", support_strength=0.85)],
            does_not_prove=self.action_card.does_not_prove,
            limitations=[
                "Stationarity score does not measure gear fault severity.",
                "A stationary signal may still contain faults.",
            ],
            assumptions=[],
            quality_flags=[str(metrics["stationarity_level"])],
            recommended_next_questions=["Should downstream analysis prioritize frequency-domain or time-frequency methods?"],
        )
        return SkillResult(output={"stationarity": metrics}, evidences=[evidence])
