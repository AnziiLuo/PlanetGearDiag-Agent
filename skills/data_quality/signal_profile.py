"""阶段 1 的示例 skill ``signal_profile``。

它**只**做元数据级检查：能不能从 SignalRepository 找到 signal_id、能不能拿到采样率
和通道数。它不做任何频域 / 包络分析，因此 EvidenceObject 中明确列出
``does_not_prove``，把"齿轮故障"等更强的结论挡在外面，避免被后续 agent / report 误用。

阶段 2 之后会有更强的 ``sampling_check`` / ``saturation_check``；它们会读取真实
信号样本。本 skill 保持轻量，是为了证明**链路**已经打通：注册 → 查询 → 调用 →
ToolCallRecord → EvidenceObject → Blackboard。
"""
from __future__ import annotations

from core.ids import new_evidence_id
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from skills.action_card import SIGNAL_PROFILE_ACTION_CARD
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


class SignalProfileSkill(BaseSkill):
    action_card = SIGNAL_PROFILE_ACTION_CARD

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]) -> SkillResult:
        signal_id = str(parameters.get("signal_id", ""))
        signal_repo = context.repositories["signal_repository"]
        signal = signal_repo.get(signal_id)
        if signal is None:
            raise ValueError(f"signal not found: {signal_id}")

        output = {
            "signal_id": signal.signal_id,
            "sampling_rate_hz": signal.sampling_rate_hz,
            "duration_sec": signal.duration_sec,
            "channel_count": signal.channel_count,
            "file_format": signal.file_format,
            "basic_readability": "metadata_available",
        }
        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="signal_file_profile",
            method="signal_profile",
            confidence_hint=0.8,
            observed=output,
            supports=[
                EvidenceSupport(
                    hypothesis="data_is_available_for_basic_analysis",
                    support_strength=0.8,
                )
            ],
            does_not_prove=self.action_card.does_not_prove,
            limitations=[
                "This skill only checks metadata-level readability.",
                "It does not assess saturation, stationarity, speed variation, or fault evidence.",
            ],
        )
        return SkillResult(output=output, evidences=[evidence])
