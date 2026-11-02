"""阶段 2 单元测试：``SegmentQualityRankerSkill``。

Stage 2 的 segment ranking 不是诊断结论，只是给后续工具一个粗筛；本测试覆盖：
1. 没有饱和 / 缺失 / 非平稳 → quality_score 接近 1.0；
2. 严重饱和 → quality_score 显著下降，warnings 非空；
3. 非平稳 → recommended_for 切换为 time_frequency / order_domain。
"""
from __future__ import annotations

from core.ids import new_asset_id, new_signal_id
from db.repositories.asset_repository import AssetRepository
from db.repositories.signal_repository import SignalRepository
from schemas.asset_schema import AssetCreateRequest
from schemas.signal_schema import SignalRecord
from skills.base_skill import SkillExecutionContext
from skills.data_quality.segment_quality_ranker import SegmentQualityRankerSkill


def _seed_asset_and_signal(db_session) -> str:
    """注入一条 Asset + SignalRecord（满足外键），返回 signal_id。"""
    asset_repo = AssetRepository(db_session)
    asset_id = new_asset_id()
    asset_repo.create(
        asset_id,
        AssetCreateRequest(
            asset_name="seg_rank_test",
            gearbox_type="single_stage_planetary",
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
            sensors=[
                {
                    "channel_name": "CH1",
                    "sensor_type": "accelerometer",
                    "position": "housing_radial",
                    "unit": "g",
                }
            ],
        ),
    )
    signal_repo = SignalRepository(db_session)
    record = SignalRecord(
        signal_id=new_signal_id(),
        asset_id=asset_id,
        file_uri="local://fake.csv",
        sampling_rate_hz=51200.0,
        signal_unit="g",
        channel_names=["CH1"],
        channel_count=1,
        duration_sec=10.0,
        file_format="csv",
        tachometer_available=False,
        description=None,
    )
    signal_repo.create(record, metadata={}, preview={})
    return record.signal_id


def _ctx(db_session, signal_id: str) -> SkillExecutionContext:
    return SkillExecutionContext(
        session_id="session_rank",
        asset_id="ASSET_TEST",
        signal_ids=[signal_id],
        repositories={"signal_repository": SignalRepository(db_session)},
    )


def test_segment_quality_ranker_clean_signal(db_session) -> None:
    """干净信号 → quality_score ≥ 0.9，分析域为 frequency/envelope。"""
    sig_id = _seed_asset_and_signal(db_session)
    result = SegmentQualityRankerSkill().run(
        _ctx(db_session, sig_id),
        {
            "signal_id": sig_id,
            "stationarity_level": "stationary",
            "saturation_flag": False,
            "missing_ratio": 0.0,
        },
    )
    segs = result.output["segments"]
    assert len(segs) == 1
    assert segs[0]["quality_score"] >= 0.9
    assert "frequency_domain" in segs[0]["recommended_for"]


def test_segment_quality_ranker_saturated_signal(db_session) -> None:
    """饱和的信号 → quality_score 明显下降，并附带 warning。"""
    sig_id = _seed_asset_and_signal(db_session)
    result = SegmentQualityRankerSkill().run(
        _ctx(db_session, sig_id),
        {
            "signal_id": sig_id,
            "stationarity_level": "stationary",
            "saturation_flag": True,
            "missing_ratio": 0.0,
        },
    )
    segs = result.output["segments"]
    assert segs[0]["quality_score"] < 0.6
    assert segs[0]["warnings"], "低质量段必须有 warning"


def test_segment_quality_ranker_non_stationary(db_session) -> None:
    """非平稳信号应推荐时频 / 阶次域。"""
    sig_id = _seed_asset_and_signal(db_session)
    result = SegmentQualityRankerSkill().run(
        _ctx(db_session, sig_id),
        {
            "signal_id": sig_id,
            "stationarity_level": "non_stationary",
            "saturation_flag": False,
            "missing_ratio": 0.0,
        },
    )
    recommended = result.output["segments"][0]["recommended_for"]
    assert "time_frequency_domain" in recommended
    assert "order_domain" in recommended


def test_segment_quality_ranker_emits_evidence_with_does_not_prove(db_session) -> None:
    """每条 evidence 必须显式列出 does_not_prove 防 over-claim。"""
    sig_id = _seed_asset_and_signal(db_session)
    result = SegmentQualityRankerSkill().run(
        _ctx(db_session, sig_id),
        {
            "signal_id": sig_id,
            "stationarity_level": "stationary",
            "saturation_flag": False,
            "missing_ratio": 0.0,
        },
    )
    assert result.evidences
    assert "gear_fault" in result.evidences[0].does_not_prove
