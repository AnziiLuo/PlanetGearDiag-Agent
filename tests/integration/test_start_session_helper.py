"""``app/_helpers/start_session_atomic`` 集成测试.

覆盖:
- 正常路径: ``start_session_atomic`` 等价于原 ``routes_sessions.start_session``,
  写出 session + blackboard + 12 hypothesis + audit_log;
- 前置校验: asset_id / signal_ids 缺失抛 ``SessionStartValidationError``;
- 失败回滚: mock 让 HypothesisAgent.initialize_session 抛异常时, session 与
  blackboard 行不留下, 验证 best-effort 清理生效;
- preflight refutes: 元数据非法时直接 refutes 出去, 跳过下游 skill.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app._helpers.start_session import (
    SessionStartValidationError,
    start_session_atomic,
)
from core.ids import new_asset_id, new_signal_id
from db.models import (
    AuditLogModel,
    BlackboardModel,
    DiagnosticSessionModel,
    EvidenceModel,
    HypothesisModel,
)
from db.repositories.asset_repository import AssetRepository
from db.repositories.signal_repository import SignalRepository
from schemas.asset_schema import AssetCreateRequest
from schemas.session_schema import DiagnosticSessionCreateRequest
from schemas.signal_schema import SignalRecord


def _seed_asset_and_signal(db_session: Session, sample_asset_payload: dict) -> tuple[str, str]:
    asset = AssetRepository(db_session).create(
        new_asset_id(), AssetCreateRequest(**sample_asset_payload)
    )
    signal = SignalRecord(
        signal_id=new_signal_id(),
        asset_id=asset.asset_id,
        file_uri="local://signals/x.csv",
        sampling_rate_hz=1000.0,
        signal_unit="g",
        channel_count=1,
        duration_sec=1.0,
        file_format="csv",
        channel_names=["CH1"],
        tachometer_available=False,
    )
    SignalRepository(db_session).create(
        signal,
        metadata={},
        preview={"sample_count": 1000, "channel_count": 1, "duration_sec": 1.0, "file_format": "csv"},
    )
    return asset.asset_id, signal.signal_id


def test_start_session_atomic_happy_path(db_session: Session, sample_asset_payload: dict) -> None:
    """正常调用时 4 步副作用全部生效，与原 ``start_session`` 行为等价。"""
    asset_id, signal_id = _seed_asset_and_signal(db_session, sample_asset_payload)

    out = start_session_atomic(
        DiagnosticSessionCreateRequest(
            asset_id=asset_id,
            signal_ids=[signal_id],
            user_goal="阶段 5 PR 5.3 helper happy path",
        ),
        db=db_session,
    )

    assert out.session_id.startswith("DS_")
    assert out.blackboard_initialized is True

    # blackboard / hypotheses / audit_log 都应已写入
    bb = db_session.get(BlackboardModel, out.session_id)
    assert bb is not None
    hypotheses = db_session.scalars(
        select(HypothesisModel).where(HypothesisModel.session_id == out.session_id)
    ).all()
    assert len(hypotheses) >= 1, "HypothesisAgent.initialize_session 必须写至少 1 行"
    audit = db_session.scalars(
        select(AuditLogModel).where(
            AuditLogModel.session_id == out.session_id,
            AuditLogModel.event_type == "session_started",
        )
    ).all()
    assert len(audit) == 1, "session_started audit 应只有 1 条"

    # deterministic 前置应已 emit 4 类 evidence（含 baseline 冲击性体检）。
    # 注意：fixture 的 signal file_uri 指向不存在的文件，baseline_impulsiveness_check
    # 会走容错降级分支（只产 carrier baseline support evidence），但 evidence_type 仍在。
    evidence_types = {
        ev.evidence_type
        for ev in db_session.scalars(
            select(EvidenceModel).where(EvidenceModel.session_id == out.session_id)
        ).all()
    }
    assert evidence_types == {
        "metadata_completeness",
        "unit_conversion",
        "operating_condition",
        "baseline_impulsiveness",
    }, f"前置 evidence_type 应为 4 类，实际: {evidence_types}"

    # baseline_impulsiveness 前置给 carrier_modulation_only 托底（current_score > 0），
    # 修复它在历史 run 中被清零、LLM 无从把它当候选比较的问题。
    carrier = db_session.scalars(
        select(HypothesisModel).where(
            HypothesisModel.session_id == out.session_id,
            HypothesisModel.name == "carrier_modulation_only",
        )
    ).one()
    assert carrier.current_score > 0, (
        f"carrier_modulation_only 应被 baseline 托底，current_score={carrier.current_score}"
    )


def test_start_session_atomic_missing_asset(db_session: Session) -> None:
    """asset_id 不存在 → SessionStartValidationError，无任何写入。"""
    # schema 要求 signal_ids 至少 1 个，但 asset 校验先于 signal 校验，所以这里
    # 传一个不存在的 signal_id 也无所谓 —— 期望先在 asset 这一步 fail-fast。
    with pytest.raises(SessionStartValidationError, match="asset not found"):
        start_session_atomic(
            DiagnosticSessionCreateRequest(
                asset_id="DOES_NOT_EXIST",
                signal_ids=["SIG_NOT_USED"],
                user_goal="missing asset test",
            ),
            db=db_session,
        )
    assert db_session.scalars(select(DiagnosticSessionModel)).all() == []


def test_start_session_atomic_missing_signal(
    db_session: Session, sample_asset_payload: dict
) -> None:
    """signal_id 不存在 → SessionStartValidationError，无任何写入。"""
    asset_id, _ = _seed_asset_and_signal(db_session, sample_asset_payload)
    with pytest.raises(SessionStartValidationError, match="signals not found"):
        start_session_atomic(
            DiagnosticSessionCreateRequest(
                asset_id=asset_id,
                signal_ids=["DOES_NOT_EXIST"],
                user_goal="missing signal test",
            ),
            db=db_session,
        )
    assert db_session.scalars(select(DiagnosticSessionModel)).all() == []


def test_start_session_atomic_rollback_on_hypothesis_failure(
    db_session: Session, sample_asset_payload: dict
) -> None:
    """HypothesisAgent.initialize_session 抛异常时，session + blackboard 都不留下。

    业务异常仍然冒泡到调用方，但 best-effort 清理保证数据库不留半成品。
    """
    asset_id, signal_id = _seed_asset_and_signal(db_session, sample_asset_payload)

    with patch(
        "app._helpers.start_session.HypothesisAgent.initialize_session",
        side_effect=RuntimeError("simulated hypothesis catalog load failure"),
    ):
        with pytest.raises(RuntimeError, match="simulated hypothesis catalog"):
            start_session_atomic(
                DiagnosticSessionCreateRequest(
                    asset_id=asset_id,
                    signal_ids=[signal_id],
                    user_goal="hypothesis failure rollback test",
                ),
                db=db_session,
            )

    # session 与 blackboard 都应已被清理
    sessions = db_session.scalars(select(DiagnosticSessionModel)).all()
    blackboards = db_session.scalars(select(BlackboardModel)).all()
    hypotheses = db_session.scalars(select(HypothesisModel)).all()
    assert sessions == [], f"清理失败：仍有 session 行 {[s.session_id for s in sessions]}"
    assert blackboards == [], "清理失败：仍有 blackboard 行"
    assert hypotheses == [], "清理失败：仍有 hypothesis 行"


def test_start_session_atomic_preflight_refutes_on_invalid_metadata(
    db_session: Session, sample_asset_payload: dict
) -> None:
    """gear_config 含物理不合理齿数时，metadata_validator 应 emit refutes，
    导致所有 gear/bearing local fault 的 ``current_score`` 跌到 prior 之下。
    """
    # 改齿数到物理不合理区间外（sun=5 < lower bound 10）→ 触发 errors
    bad_payload = dict(sample_asset_payload)
    bad_payload["gear_config"] = dict(sample_asset_payload["gear_config"], sun_teeth=5)
    asset_id, signal_id = _seed_asset_and_signal(db_session, bad_payload)

    out = start_session_atomic(
        DiagnosticSessionCreateRequest(
            asset_id=asset_id,
            signal_ids=[signal_id],
            user_goal="invalid metadata test",
        ),
        db=db_session,
    )

    # 前置 evidence 已落库
    md_evidence = db_session.scalars(
        select(EvidenceModel).where(
            EvidenceModel.session_id == out.session_id,
            EvidenceModel.evidence_type == "metadata_completeness",
        )
    ).all()
    assert len(md_evidence) == 1, "metadata_completeness evidence 应有 1 条"
    assert md_evidence[0].refutes, "is_valid=False 时 metadata_validator 应 emit refutes"

    # 4 类 local fault 假设的分数应被 refutes 压到 prior 以下
    hypotheses = {
        h.name: h
        for h in db_session.scalars(
            select(HypothesisModel).where(HypothesisModel.session_id == out.session_id)
        ).all()
    }
    for name in (
        "sun_gear_local_fault",
        "ring_gear_local_fault",
        "planet_gear_local_fault",
        "planet_bearing_fault",
    ):
        h = hypotheses[name]
        assert h.current_score < h.prior, (
            f"{name} current_score={h.current_score} 应小于 prior={h.prior}（refutes 起效）"
        )
