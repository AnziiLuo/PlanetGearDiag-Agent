"""skill 的 ActionCard 重新导出（``SkillActionCard``）。

所有 skill 通过 ``action_card`` 类属性暴露 ``SkillActionCard``，
本模块只是把 ``schemas.skill_schema.SkillActionCard`` 重新导出，
方便 skill 文件少写一个 import 行。
"""

from __future__ import annotations

from schemas.skill_schema import SkillActionCard


SIGNAL_PROFILE_ACTION_CARD = SkillActionCard(
    name="signal_profile",
    description="Inspect signal metadata-level readability and basic profile.",
    diagnostic_intents=["validate_signal_readability", "check_metadata_integrity"],
    required_inputs=["signal_id"],
    outputs=["signal_profile", "signal_file_profile_evidence"],
    does_not_prove=[
        "gear_fault",
        "fault_component_location",
        "signal_quality_sufficient_for_frequency_analysis",
    ],
)
