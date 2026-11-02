"""阶段 2 单元测试：``GearConfigValidatorSkill``。

覆盖《阶段二规划.md》18.1 列出的三种典型场景：
1. 正常构型 → 校验通过、reliability=high；
2. 齿数关系 ``Z_r != Z_s + 2 Z_p`` → 通过但产生 warning；
3. 缺失 ring_teeth → 校验失败、有 errors。

关键检查点：
- 不应该抛异常（即使配置不合法）；
- 必须返回 EvidenceObject，且 ``does_not_prove`` 中包含 ``gear_fault``。
"""
from __future__ import annotations

from core.ids import new_asset_id
from db.repositories.asset_repository import AssetRepository
from db.repositories.signal_repository import SignalRepository
from schemas.asset_schema import AssetCreateRequest
from schemas.signal_schema import SignalRecord
from skills.base_skill import SkillExecutionContext
from skills.planetary_kinematics.gear_config_validator import GearConfigValidatorSkill


def _build_context(db_session, gear_config: dict) -> SkillExecutionContext:
    """注入 AssetRepository fixture，并构造一个最小 SkillExecutionContext。"""
    repo = AssetRepository(db_session)
    asset_request = AssetCreateRequest(
        asset_name="gear_validator_test",
        gearbox_type="single_stage_planetary",
        gear_config=gear_config,
        sensors=[
            {
                "channel_name": "CH1",
                "sensor_type": "accelerometer",
                "position": "housing_radial",
                "unit": "g",
            }
        ],
    )
    asset = repo.create(new_asset_id(), asset_request)
    return SkillExecutionContext(
        session_id="session_test",
        asset_id=asset.asset_id,
        signal_ids=[],
        repositories={"asset_repository": repo},
    )


def test_gear_config_validator_normal_topology(db_session) -> None:
    """齿数满足 Z_r=Z_s+2*Z_p、speed/topology 完整 → is_valid=True。"""
    ctx = _build_context(
        db_session,
        gear_config={
            "sun_teeth": 28,
            "planet_teeth": 36,
            "ring_teeth": 100,
            "planet_count": 4,
            "fixed_member": "ring",
            "input_member": "sun",
            "output_member": "carrier",
            "nominal_speed": {"member": "sun", "value": 1800.0, "unit": "rpm"},
        },
    )
    result = GearConfigValidatorSkill().run(ctx, {})
    assert result.output["is_valid"] is True
    assert result.output["reliability"] == "high"
    assert result.evidences, "必须返回至少一条 EvidenceObject"
    assert "gear_fault" in result.evidences[0].does_not_prove


def test_gear_config_validator_inconsistent_teeth(db_session) -> None:
    """齿数关系不满足时不应抛错，但应产生 warning。"""
    ctx = _build_context(
        db_session,
        gear_config={
            "sun_teeth": 28,
            "planet_teeth": 35,
            "ring_teeth": 100,  # 不等于 28 + 2*35 = 98
            "planet_count": 4,
            "fixed_member": "ring",
            "input_member": "sun",
            "output_member": "carrier",
            "nominal_speed": {"member": "sun", "value": 1800.0, "unit": "rpm"},
        },
    )
    result = GearConfigValidatorSkill().run(ctx, {})
    assert result.output["is_valid"] is True
    warnings = result.output.get("warnings", [])
    assert any("ring_teeth" in w for w in warnings), "齿数不一致应产生 warning"


def test_gear_config_validator_missing_ring_teeth(db_session) -> None:
    """缺少 ring_teeth → is_valid=False，errors 非空。"""
    ctx = _build_context(
        db_session,
        gear_config={
            "sun_teeth": 28,
            "planet_teeth": 36,
            "ring_teeth": None,
            "planet_count": 4,
            "fixed_member": "ring",
            "input_member": "sun",
            "output_member": "carrier",
            "nominal_speed": {"member": "sun", "value": 1800.0, "unit": "rpm"},
        },
    )
    result = GearConfigValidatorSkill().run(ctx, {})
    assert result.output["is_valid"] is False
    assert result.output["errors"]


def test_gear_config_validator_missing_nominal_speed(db_session) -> None:
    """缺少 nominal_speed → 校验失败，reliability=insufficient。"""
    ctx = _build_context(
        db_session,
        gear_config={
            "sun_teeth": 28,
            "planet_teeth": 36,
            "ring_teeth": 100,
            "planet_count": 4,
            "fixed_member": "ring",
            "input_member": "sun",
            "output_member": "carrier",
        },
    )
    result = GearConfigValidatorSkill().run(ctx, {})
    assert result.output["is_valid"] is False
    assert result.output["reliability"] == "insufficient"


def test_gear_config_validator_prefers_signal_nominal_speed(db_session) -> None:
    ctx = _build_context(
        db_session,
        gear_config={
            "sun_teeth": 28,
            "planet_teeth": 36,
            "ring_teeth": 100,
            "planet_count": 4,
            "fixed_member": "ring",
            "input_member": "sun",
            "output_member": "carrier",
            "nominal_speed": None,
        },
    )
    signal_repo = SignalRepository(db_session)
    signal = signal_repo.create(
        SignalRecord(
            signal_id="SIG_signal_speed",
            asset_id=ctx.asset_id,
            file_uri="object://dummy",
            sampling_rate_hz=1000.0,
            signal_unit="g",
            channel_count=1,
            duration_sec=1.0,
            file_format="npy",
            channel_names=["CH1"],
            tachometer_available=False,
            nominal_speed={"member": "sun", "value": 600.0, "unit": "rpm"},  # type: ignore[arg-type]
        ),
        metadata={},
        preview={},
    )
    ctx.signal_ids.append(signal.signal_id)
    ctx.repositories["signal_repository"] = signal_repo

    result = GearConfigValidatorSkill().run(ctx, {"signal_id": signal.signal_id})
    assert result.output["is_valid"] is True
    assert result.output["nominal_speed_source"] == "signal"
    assert result.output["normalized_config"]["nominal_speed"]["value"] == 600.0


# ---------------------------------------------------------------------------
# 2026-07-15: output_member 自动推断 (schema 层 model_validator)
# ---------------------------------------------------------------------------

def test_output_member_inferred_from_fixed_and_input():
    from schemas.gear_schema import GearConfigModel

    cfg = GearConfigModel(fixed_member="ring", input_member="sun")
    assert cfg.output_member == "carrier"
    cfg = GearConfigModel(fixed_member="sun", input_member="ring")
    assert cfg.output_member == "carrier"
    cfg = GearConfigModel(fixed_member="carrier", input_member="sun")
    assert cfg.output_member == "ring"


def test_output_member_not_inferred_when_ambiguous_or_explicit():
    from schemas.gear_schema import GearConfigModel

    # 显式提供 → 不覆盖
    cfg = GearConfigModel(fixed_member="ring", input_member="sun", output_member="carrier")
    assert cfg.output_member == "carrier"
    # fixed==input 非法组合 → 不推断 (交给 validator skill 报错)
    cfg = GearConfigModel(fixed_member="sun", input_member="sun")
    assert cfg.output_member is None
    # 信息不足 → 保持 None
    assert GearConfigModel(fixed_member="ring").output_member is None
    assert GearConfigModel().output_member is None
