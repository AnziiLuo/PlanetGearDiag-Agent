"""阶段 5 PR 5.3：``start_session_atomic`` 公共 helper。

抽自 ``app/api/routes_sessions.start_session`` 中的 4 步副作用：

1. ``SessionRepository.create``         —— 写 ``diagnostic_sessions`` 行
2. ``BlackboardStateManager.initialize`` —— 写 ``blackboard_snapshots`` 初始快照
3. ``HypothesisAgent.initialize_session`` —— 写候选 hypothesis 行（数量以 configs/hypothesis_space.yaml 为准）
4. ``AuditLogger.log("session_started")`` —— 写一条 ``audit_logs``

为什么抽出来
------------
- ``app/api/routes_sessions.start_session`` 与 ``evaluation/runners/task_session_factory``
  都需要"启动一个 DiagnosticSession"，但前者是 FastAPI 路由（用 ``HTTPException``
  报错），后者是 Python 调用方（用 ``ValueError`` 报错）。本 helper 用
  ``ValueError`` 作为业务错误，路由层 wrapper 负责转成 ``HTTPException``。

事务语义（``app模块分析与修改.md`` §5.4 D2）
--------------------------------------------
现状：4 步连续 ``self.db.commit()``，第三步（HypothesisAgent.initialize_session）
失败时 session + blackboard 已经写库，留下"半初始化的 session"。本 helper 用
"best-effort 清理"实现近似事务回滚：

- 每写一步就在 ``_PartialState`` 里登记，捕获到任何异常时按反序删除，确保
  数据库不留下半成品；
- 不引入 ``with db.begin()`` 的真事务模型 —— 现有 repository 内部都自己
  ``self.db.commit()``，与外层显式事务模型冲突；改为 best-effort 是工程
  折中（Repository 全量改造在 v3 显式排除清单里）。

调用方示例
----------
.. code-block:: python

    # routes 层（FastAPI）
    @router.post("/start")
    def start_session(payload, db=Depends(db_dep)) -> DiagnosticSessionResponse:
        try:
            return start_session_atomic(payload, db=db)
        except SessionStartValidationError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # evaluation runners
    response = start_session_atomic(payload, db=self.db)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import delete
from sqlalchemy.orm import Session

from agents.hypothesis_agent import HypothesisAgent
from blackboard.blackboard import build_initial_blackboard
from blackboard.state_manager import BlackboardStateManager
from core.ids import new_session_id
from db.models import (
    BlackboardModel,
    DiagnosticSessionModel,
    EvidenceModel,
    HypothesisModel,
)
from db.repositories.asset_repository import AssetRepository
from db.repositories.blackboard_repository import BlackboardRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.session_repository import SessionRepository
from db.repositories.signal_repository import SignalRepository
from audit.audit_logger import AuditLogger
from schemas.session_schema import (
    DiagnosticSessionCreateRequest,
    DiagnosticSessionResponse,
)
from skills.base_skill import SkillExecutionContext
from skills.context.baseline_impulsiveness_check import BaselineImpulsivenessCheckSkill
from skills.context.metadata_validator import MetadataValidatorSkill
from skills.context.speed_reference_validator import SpeedReferenceValidatorSkill
from skills.context.operating_condition_parser import OperatingConditionParserSkill
from skills.context.unit_converter import UnitConverterSkill

_logger = logging.getLogger(__name__)


class SessionStartValidationError(ValueError):
    """业务前置校验失败（asset / signal 不存在）。

    路由层捕获此异常并转成 ``HTTPException(404)``；evaluation runner 让它
    冒泡，让上游 BenchmarkRunner 决定是 skip 还是 fail。
    """


@dataclass
class _PartialState:
    """记录每个写入步骤的完成情况，便于失败时按反序清理。"""

    session_id: str | None = None
    blackboard_written: bool = False
    hypotheses_written: bool = False
    preflight_done: bool = False


_GOAL_TEETH_PATTERNS = {
    "sun_teeth": (r"太阳轮[^0-9]{0,4}(\d{1,3})\s*齿", r"\bsun[^0-9]{0,10}(\d{1,3})\s*(?:teeth|齿)"),
    "planet_teeth": (r"行星轮[^0-9]{0,4}(\d{1,3})\s*齿", r"\bplanet[^0-9]{0,10}(\d{1,3})\s*(?:teeth|齿)"),
    "ring_teeth": (r"(?:内?齿圈|外圈)[^0-9]{0,4}(\d{1,3})\s*齿", r"\bring[^0-9]{0,10}(\d{1,3})\s*(?:teeth|齿)"),
}
_GOAL_RPM_PATTERN = r"(\d{2,6}(?:\.\d+)?)\s*(?:rpm|r/min|转/分|转每分)"


def _extract_goal_claims(user_goal: str) -> dict[str, float]:
    """A4 (PoC改进建议): 从 user_goal 文本抽齿数与转速 (正则, 抽不到就跳过)。"""
    import re

    claims: dict[str, float] = {}
    text = user_goal or ""
    for field, patterns in _GOAL_TEETH_PATTERNS.items():
        for pat in patterns:
            m = re.search(pat, text, flags=re.IGNORECASE)
            if m:
                claims[field] = float(m.group(1))
                break
    m = re.search(_GOAL_RPM_PATTERN, text, flags=re.IGNORECASE)
    if m:
        claims["rpm"] = float(m.group(1))
    return claims


def _check_goal_config_consistency(user_goal: str, gear_config: object) -> list[str]:
    """A4: user_goal 与 gear_config 双写一致性 —— 文本说 1800rpm、config 是 600rpm
    这类矛盾此前不会被发现 (齿数/转速在两处人工双写)。返回 warning 列表。"""
    claims = _extract_goal_claims(user_goal)
    if not claims:
        return []
    cfg = gear_config if isinstance(gear_config, dict) else None
    if cfg is None and gear_config is not None:
        try:
            cfg = gear_config.model_dump()  # type: ignore[union-attr]
        except Exception:  # noqa: BLE001
            cfg = None
    if not cfg:
        return []
    warnings: list[str] = []
    for field in ("sun_teeth", "planet_teeth", "ring_teeth"):
        goal_v = claims.get(field)
        cfg_v = cfg.get(field)
        if goal_v is not None and cfg_v is not None and float(cfg_v) != goal_v:
            warnings.append(
                f"A4 gear_config 与 user_goal 不一致: {field} 文本={goal_v:g} vs config={cfg_v} "
                "(齿数错误会让全部理论频率失真, 请核对输入)"
            )
    goal_rpm = claims.get("rpm")
    nominal = cfg.get("nominal_speed") if isinstance(cfg.get("nominal_speed"), dict) else None
    if goal_rpm is not None and nominal and str(nominal.get("unit", "")).lower() == "rpm":
        try:
            cfg_rpm = float(nominal.get("value"))
        except (TypeError, ValueError):
            cfg_rpm = None
        if cfg_rpm is not None and abs(cfg_rpm - goal_rpm) > 0.05 * max(goal_rpm, 1.0):
            warnings.append(
                f"A4 转速双写矛盾: user_goal 文本={goal_rpm:g}rpm vs gear_config={cfg_rpm:g}rpm "
                "(gear_config_input_error 先验已上调)"
            )
    return warnings


def _cleanup_partial(db: Session, state: _PartialState) -> None:
    """Best-effort 清理半初始化的 session 行。

    清理顺序与写入相反（preflight evidence → hypothesis → blackboard → session），
    避免外键约束冲突。任何一步清理失败都打 warning 但继续，不掩盖原始业务异常。
    """
    if state.session_id is None:
        return
    try:
        if state.preflight_done:
            db.execute(
                delete(EvidenceModel).where(
                    EvidenceModel.session_id == state.session_id
                )
            )
        if state.hypotheses_written:
            db.execute(
                delete(HypothesisModel).where(
                    HypothesisModel.session_id == state.session_id
                )
            )
        if state.blackboard_written:
            db.execute(
                delete(BlackboardModel).where(
                    BlackboardModel.session_id == state.session_id
                )
            )
        db.execute(
            delete(DiagnosticSessionModel).where(
                DiagnosticSessionModel.session_id == state.session_id
            )
        )
        db.commit()
    except Exception as exc:  # noqa: BLE001 — 清理失败不能掩盖原始异常
        _logger.warning(
            "session start cleanup failed for session_id=%s: %s",
            state.session_id,
            exc,
        )
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass


def start_session_atomic(
    payload: DiagnosticSessionCreateRequest,
    *,
    db: Session,
) -> DiagnosticSessionResponse:
    """启动一个 DiagnosticSession（4 步原子副作用）。

    Parameters
    ----------
    payload
        必含 ``asset_id`` / ``signal_ids`` / ``user_goal``。
    db
        已 open 的 SQLAlchemy session；调用方负责 close。

    Raises
    ------
    SessionStartValidationError
        ``asset_id`` 或 ``signal_ids`` 在数据库中不存在。
    Exception
        任何下游写入异常会冒泡，调用前的写入会被 best-effort 清理。
    """
    # 1. 前置校验（无 DB 写入）
    asset_repo = AssetRepository(db)
    signal_repo = SignalRepository(db)
    if asset_repo.get(payload.asset_id) is None:
        raise SessionStartValidationError(f"asset not found: {payload.asset_id}")
    missing = [
        signal_id
        for signal_id in payload.signal_ids
        if signal_repo.get(signal_id) is None
    ]
    if missing:
        raise SessionStartValidationError(f"signals not found: {missing}")

    state = _PartialState()
    try:
        # 1.5 A3 (PoC改进建议): signal 级缺标称转速而 asset 级有 → 迁移写一次到
        # signal.metadata_json, 消除两级二义 (每次 resolver fallback 的 legacy 警告)。
        asset = asset_repo.get(payload.asset_id)
        asset_gear_config = getattr(asset, "gear_config", None) if asset is not None else None
        asset_nominal = None
        if isinstance(asset_gear_config, dict):
            asset_nominal = asset_gear_config.get("nominal_speed")
        elif asset_gear_config is not None:
            asset_nominal = getattr(asset_gear_config, "nominal_speed", None)
        if asset_nominal is not None:
            from schemas.gear_schema import NominalSpeed

            try:
                nominal_model = (
                    asset_nominal
                    if isinstance(asset_nominal, NominalSpeed)
                    else NominalSpeed.model_validate(asset_nominal)
                )
            except Exception:  # noqa: BLE001 — 老数据形状不对就跳过迁移
                nominal_model = None
            if nominal_model is not None:
                for signal_id in payload.signal_ids:
                    sig = signal_repo.get(signal_id)
                    if sig is not None and sig.nominal_speed is None:
                        signal_repo.update_nominal_speed(
                            signal_id, nominal_model, migrated_from="asset.gear_config"
                        )
                        _logger.info(
                            "A3: migrated nominal_speed from asset.gear_config to signal %s",
                            signal_id,
                        )

        # 2. 写 diagnostic_sessions
        session_id = new_session_id()
        session_repo = SessionRepository(db)
        created = session_repo.create(
            session_id=session_id,
            asset_id=payload.asset_id,
            signal_ids=payload.signal_ids,
            user_goal=payload.user_goal,
            blackboard_initialized=True,
        )
        state.session_id = created.session_id

        # 3. 写 blackboard_snapshots 初始快照
        blackboard_state = build_initial_blackboard(
            session_id=session_id,
            asset_id=payload.asset_id,
            signal_ids=payload.signal_ids,
            user_goal=payload.user_goal,
        )
        # A4: user_goal 与 gear_config 一致性校验, 矛盾写 blackboard warning。
        goal_config_warnings = _check_goal_config_consistency(payload.user_goal, asset_gear_config)
        if goal_config_warnings:
            blackboard_state.warnings.extend(goal_config_warnings)
        BlackboardStateManager(BlackboardRepository(db)).initialize(blackboard_state)
        state.blackboard_written = True

        # 4. 写候选 hypothesis（configs/hypothesis_space.yaml 为单一真相）
        hypothesis_agent = HypothesisAgent(db)
        hypothesis_agent.initialize_session(created.session_id)
        state.hypotheses_written = True

        # 4.5 deterministic 前置 skill：metadata 完整性 / 单位归一化 / 工况标称
        #     / baseline 冲击性体检。
        #
        # 这些 skill 不在 LLM controller 的 tool 列表里（已从 app/dependencies.py
        # 移出 registry），由本步骤硬编码触发。每个 skill 产 evidence 落
        # evidence_objects 表，再喂给 HypothesisAgent.update_from_new_evidence
        # 让 supports/refutes 起效（例如 metadata 缺关键字段时反驳 4 类 local fault；
        # baseline_impulsiveness_check 给 carrier_modulation_only 托底 + kurtosis 低时
        # 弱反证 local fault）。
        #
        # 为什么不走 SignalAgent.run_skill：那条路落 tool_calls 表，会污染 PoC trace。
        # object_store 用 get_object_store() 进程级单例直接注入，不扩 start_session_atomic
        # 签名（baseline_impulsiveness_check 需要它读全信号算 kurtosis）。
        from app.dependencies import get_object_store

        preflight_ctx = SkillExecutionContext(
            session_id=created.session_id,
            asset_id=payload.asset_id,
            signal_ids=list(payload.signal_ids),
            repositories={
                "asset_repository": asset_repo,
                "signal_repository": signal_repo,
                "object_store": get_object_store(),
            },
        )
        evidence_repo = EvidenceRepository(db)
        preflight_evidence_ids: list[str] = []
        speed_warnings: list[str] = []
        for skill_cls in (
            MetadataValidatorSkill,
            UnitConverterSkill,
            OperatingConditionParserSkill,
            BaselineImpulsivenessCheckSkill,
            SpeedReferenceValidatorSkill,  # P0-4: 标称转速 vs GMF 谐波族 ±10% 核验
        ):
            result = skill_cls().run(preflight_ctx, parameters={})
            if skill_cls is SpeedReferenceValidatorSkill:
                speed_warnings = list((result.output or {}).get("warnings") or [])
            if not result.evidences:
                continue
            persisted = evidence_repo.create_many(result.evidences)
            preflight_evidence_ids.extend(ev.evidence_id for ev in persisted)
        # P0-4: 转速失配警告写 blackboard，供报告层与 finalize 一致性闸（P1-2）读取。
        if speed_warnings:
            bb_repo = BlackboardRepository(db)
            current_bb = bb_repo.get(created.session_id)
            if current_bb is not None:
                updated_bb = current_bb.model_copy(deep=True)
                updated_bb.warnings.extend(speed_warnings)
                bb_repo.upsert(updated_bb)
        state.preflight_done = True
        # A4: 双写矛盾 → gear_config_input_error 先验上调 (0.3 支持强度的 preflight evidence)。
        if goal_config_warnings:
            from core.ids import new_evidence_id
            from schemas.evidence_schema import EvidenceObject, EvidenceSupport

            mismatch_evidence = EvidenceObject(
                evidence_id=new_evidence_id(),
                session_id=created.session_id,
                evidence_type="goal_config_consistency",
                method="goal_config_consistency_check",
                confidence_hint=0.85,
                observed={"warnings": goal_config_warnings, "user_goal_excerpt": payload.user_goal[:200]},
                supports=[EvidenceSupport(hypothesis="gear_config_input_error", support_strength=0.3)],
                does_not_prove=["fault_location", "fault_severity"],
                limitations=["Regex extraction from free text; only detects explicit numeric mismatches."],
            )
            persisted = evidence_repo.create_many([mismatch_evidence])
            preflight_evidence_ids.extend(ev.evidence_id for ev in persisted)
        if preflight_evidence_ids:
            hypothesis_agent.update_from_new_evidence(
                created.session_id, preflight_evidence_ids
            )

        # 5. 写 audit_logs
        AuditLogger(db).log(
            "session_started",
            payload={"session_id": created.session_id},
            session_id=created.session_id,
        )
        return created
    except Exception:
        _cleanup_partial(db, state)
        raise


__all__ = ["SessionStartValidationError", "start_session_atomic"]
