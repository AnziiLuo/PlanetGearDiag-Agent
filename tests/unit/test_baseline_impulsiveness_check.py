"""``baseline_impulsiveness_check`` 前置 skill 单元测试。

直接调 ``BaselineImpulsivenessCheckSkill.run``，覆盖三条路径：
- 低 kurtosis（纯正弦）→ supports carrier（P0-3 后不再 refute 局部故障，
  带内级反证职责移交 impulsiveness_coverage_check）；
- 高 kurtosis（稀疏冲击）→ 不发 carrier support、不 refute（判定让给后续 SK/envelope）；
- 读信号失败 → 降级，不抛错、不发 support。
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import numpy as np

from skills.base_skill import SkillExecutionContext
from skills.context.baseline_impulsiveness_check import BaselineImpulsivenessCheckSkill


def _ctx() -> SkillExecutionContext:
    signal = MagicMock()
    signal.file_uri = "local://x.npy"
    signal_repo = MagicMock()
    signal_repo.get.return_value = signal
    return SkillExecutionContext(
        session_id="DS_TEST",
        asset_id="ASSET_TEST",
        signal_ids=["SIG_TEST"],
        repositories={"signal_repository": signal_repo, "object_store": MagicMock()},
    )


def _run_with_data(data: np.ndarray):
    with patch("skills.context.baseline_impulsiveness_check.SignalReader") as mock_reader:
        mock_reader.return_value.read.return_value = data
        return BaselineImpulsivenessCheckSkill().run(_ctx(), {})


def test_low_kurtosis_supports_carrier_without_fault_refutes() -> None:
    """P0-3 (故障诊断分析优化.md): 全局低峭度只支持 carrier, 不再反驳局部故障 ——
    全局 kurtosis 被啮合线能量稀释 (实测 sun1200 全局 3.03 / 带内 7.71)。"""
    # 纯正弦 kurtosis≈1.5 < K_LOW=4.0
    data = np.sin(np.linspace(0, 200 * np.pi, 20000)).reshape(-1, 1)
    result = _run_with_data(data)

    assert len(result.evidences) == 1
    ev_support = result.evidences[0]
    assert ev_support.observed["impulsiveness_band"] == "low"
    assert [s.hypothesis for s in ev_support.supports] == ["carrier_modulation_only"]
    assert ev_support.refutes == []


def test_high_kurtosis_no_carrier_support_no_refute() -> None:
    # 稀疏大冲击 → kurtosis 远高于 K_HIGH=5.0
    data = np.zeros(20000)
    data[::500] = 80.0
    result = _run_with_data(data.reshape(-1, 1))

    assert len(result.evidences) == 1
    ev = result.evidences[0]
    assert ev.observed["impulsiveness_band"] == "high"
    assert ev.supports == []  # 有冲击迹象，不抬高 null
    assert ev.refutes == []


def test_degraded_on_read_failure_does_not_raise() -> None:
    with patch("skills.context.baseline_impulsiveness_check.SignalReader") as mock_reader:
        mock_reader.return_value.read.side_effect = FileNotFoundError("missing raw.mat")
        result = BaselineImpulsivenessCheckSkill().run(_ctx(), {})

    assert len(result.evidences) == 1
    ev = result.evidences[0]
    assert ev.observed["degraded"] is True
    assert ev.observed["impulsiveness_band"] == "unknown"
    assert ev.supports == []  # 无信息，不抬高 null；carrier 停在 prior
    assert ev.refutes == []
