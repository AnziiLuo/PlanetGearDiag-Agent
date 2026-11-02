"""``ContextAgent``。

职责：把 6 个 ``planetary_kinematics`` skill 串成一个流水线，最终聚合成
``TheoreticalReference`` 写入数据库 + Blackboard。

调用链（与 ``docs/agents/context_agent.md`` 中的 pipeline 契约对应）：

    gear_config_validator
        ↓ （Asset.gear_config 完整性 + 齿数关系自洽）
    speed_relation_solver
        ↓ （Willis 解出 sun/ring/carrier/planet_spin）
    mesh_frequency_calculator
        ↓ （GMF + 谐波）
    sideband_candidate_generator
        ↓ （4 条候选）
    order_reference_builder
        ↓ （阶次表，缺 input_speed 时为空）
    geometry_uncertainty_checker
        ↓ （reliability 等级 + warnings）
    TheoreticalReference

阶段 2 立场：这是 *上下文构建*，不是诊断 workflow。
"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from agents.signal_agent import SignalAgent
from blackboard.state_manager import BlackboardStateManager
from core.validators import ensure_session_signal
from core.ids import new_reference_id
from db.repositories.blackboard_repository import BlackboardRepository
from db.repositories.session_repository import SessionRepository
from db.repositories.theoretical_reference_repository import TheoreticalReferenceRepository
from schemas.theoretical_reference_schema import MeshFrequencyReference, SpeedReference, TheoreticalReference
from skills.evidence_builders import common as common_refs
from skills.registry import SkillRegistry
from data.storage.local_store import LocalObjectStore

_LOG = logging.getLogger(__name__)


class ContextAgent:
    """构建 TheoreticalReference 的编排器。"""

    def __init__(self, db: Session, registry: SkillRegistry, object_store: LocalObjectStore | None = None):
        self.db = db
        self.session_repo = SessionRepository(db)
        self.signal_agent = SignalAgent(db=db, registry=registry, object_store=object_store)
        self.reference_repo = TheoreticalReferenceRepository(db)
        self.blackboard = BlackboardStateManager(BlackboardRepository(db))

    def build_context_reference(
        self,
        session_id: str,
        signal_id: str | None = None,
        max_gmf_harmonic: int = 5,
    ) -> dict[str, object]:
        """跑完 6 个 skill 并聚合成 TheoreticalReference。

        ``signal_id`` 是可选的：理论参照本身只依赖 GearConfig，但若指定 signal_id
        会把它绑定到 reference 上，便于多信号场景下区分参照。
        """
        session = self.session_repo.get(session_id)
        if session is None:
            raise ValueError(f"session not found: {session_id}")
        if signal_id is not None:
            ensure_session_signal(session.signal_ids, signal_id)

        primary_signal_id = signal_id or (session.signal_ids[0] if session.signal_ids else None)

        steps: dict[str, dict[str, object]] = {}
        skill_parameters = {"max_gmf_harmonic": max_gmf_harmonic}
        # 每个 skill 都通过 signal_agent.run_skill 调用 → 写 ToolCall + Evidence
        for skill_name in [
            "gear_config_validator",
            "speed_relation_solver",
            "mesh_frequency_calculator",
            "sideband_candidate_generator",
            "order_reference_builder",
            "geometry_uncertainty_checker",
        ]:
            payload = dict(skill_parameters)
            if primary_signal_id is not None:
                payload["signal_id"] = primary_signal_id
            result = self.signal_agent.run_skill(
                session_id=session_id,
                skill_name=skill_name,
                diagnostic_question=f"Build stage2 context with {skill_name}",
                parameters=payload,
            )
            steps[skill_name] = result.output

        # 聚合成 TheoreticalReference 并落库
        validation = steps["gear_config_validator"]
        uncertainty = steps["geometry_uncertainty_checker"]
        speed_reference = SpeedReference.model_validate(
            {
                "nominal_speed": validation.get("nominal_speed"),
                "source": validation.get("nominal_speed_source", "missing"),
                "source_path": validation.get("nominal_speed_source_path"),
                "signal_id": validation.get("nominal_speed_signal_id") or primary_signal_id,
                "asset_id": validation.get("nominal_speed_asset_id") or session.asset_id,
                "fallback_used": validation.get("legacy_asset_nominal_speed_fallback_used", False),
                "warnings": [validation["nominal_speed_warning"]] if validation.get("nominal_speed_warning") else [],
            }
        )
        assumptions = list(uncertainty["assumptions"])
        if speed_reference.source_path:
            assumptions.append(f"Nominal speed source: {speed_reference.source_path}")
        elif speed_reference.source == "missing":
            assumptions.append("Nominal speed missing from signal metadata and legacy asset gear_config")
        reference = TheoreticalReference(
            reference_id=new_reference_id(),
            session_id=session_id,
            signal_id=primary_signal_id,
            reliability=uncertainty["reliability"],
            member_speeds=steps["speed_relation_solver"]["member_speeds"],
            mesh_frequency=MeshFrequencyReference.model_validate(steps["mesh_frequency_calculator"]["mesh_frequency"]),
            sideband_candidates=steps["sideband_candidate_generator"]["sideband_candidates"],
            order_references=steps["order_reference_builder"]["order_references"],
            speed_reference=speed_reference,
            assumptions=assumptions,
            warnings=validation["warnings"] + uncertainty["warnings"] + speed_reference.warnings,
        )
        saved = self.reference_repo.upsert(reference)
        # PR 1.5: theoretical_reference_summary 必须暴露 4 个 parameterization
        # 层 builder 期望的 top-level 字段，让 SpectralParameterBuilder /
        # OrderParameterBuilder 的"智能推断"分支真生效。
        gmf_harmonics_hz = list(saved.mesh_frequency.harmonics_hz or [])
        if not gmf_harmonics_hz and saved.mesh_frequency.value_hz:
            gmf_harmonics_hz = [float(saved.mesh_frequency.value_hz)]
        # gmf_orders 取自 OrderReferenceBuilder 输出（按输入件转速归一）
        gmf_orders: list[float] = []
        for item in saved.order_references:
            if item.name == "mesh_frequency_order" or item.name.endswith("mesh_order"):
                gmf_orders.append(float(item.value_order))
        # min_sideband_spacing_hz: 取所有 sideband_candidate 的 value_hz 中最小正值
        # (匹配容差守卫语义; 猎齿等非间距参照不参与)
        sideband_values = [
            float(c.value_hz)
            for c in saved.sideband_candidates
            if c.value_hz and float(c.value_hz) > 0 and c.name not in {"hunting_tooth_frequency"}
        ]
        min_sideband_spacing_hz = min(sideband_values) if sideband_values else None
        # C2 (PoC改进建议): 全参照集(含派生族)最小相邻间距 —— 分辨率需求语义,
        # 驱动 matcher/gmf 的 nperseg 推断与 resolution quality 判定
        min_reference_gap_hz = common_refs.min_reference_gap_hz(saved)
        # default_reference_member: 优先取 normalized_config.input_member
        normalized = (validation.get("normalized_config") or {}) if isinstance(validation, dict) else {}
        default_reference_member = (
            str(normalized.get("input_member"))
            if normalized.get("input_member") in {"sun", "ring", "carrier"}
            else "input_member"
        )

        summary_payload: dict[str, object] = {
            "reliability": saved.reliability,
            "gmf_hz": saved.mesh_frequency.value_hz,
            "mesh_frequency_hz": saved.mesh_frequency.value_hz,
            "sideband_count": len(saved.sideband_candidates),
            # C1: 带宽充分性判定 (band_parameter_builder._max_candidate_hz) 需要候选清单;
            # 此前 summary 只有 sideband_count, 退化检测在生产路径静默失效。
            "sideband_candidates": [
                {"name": c.name, "value_hz": float(c.value_hz or 0.0)} for c in saved.sideband_candidates
            ],
            "speed_reference": saved.speed_reference.model_dump(mode="json") if saved.speed_reference else {},
            "gmf_harmonics_hz": gmf_harmonics_hz,
            "gmf_orders": gmf_orders,
            "min_sideband_spacing_hz": min_sideband_spacing_hz,
            "min_reference_gap_hz": min_reference_gap_hz,
            "default_reference_member": default_reference_member,
        }
        # 同步到 BlackboardState：theoretical_reference_id + summary + warnings/contraindications
        blackboard = self.blackboard.update_context_reference(
            session_id=session_id,
            reference_id=saved.reference_id,
            summary=summary_payload,
            warnings=saved.warnings,
            # reliability=insufficient 时主动登记禁忌，阻止后续频域工具
            contraindications=[] if saved.reliability != "insufficient" else ["theoretical_reference_not_reliable"],
        )
        return {
            "reference_id": saved.reference_id,
            "reliability": saved.reliability,
            "mesh_frequency": saved.mesh_frequency.model_dump(),
            "sideband_candidates": [x.model_dump() for x in saved.sideband_candidates],
            "order_references": [x.model_dump() for x in saved.order_references],
            "speed_reference": saved.speed_reference.model_dump(mode="json") if saved.speed_reference else {},
            "warnings": saved.warnings,
            "blackboard": blackboard.model_dump(mode="json"),
        }
