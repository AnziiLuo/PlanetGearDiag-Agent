"""PR (envelope refactor P1) regression: PoC blackboard_summary 字段对齐 13 步 pipeline.

修复前的 bug:
- ``agents/agentic_controller.py:_tool_call_skill`` 构造 ``blackboard_summary`` 时只塞
  ``{session_id, user_goal, quality_state}``, **漏掉了** ``latest_recommended_bands`` /
  ``theoretical_reference_summary`` / ``contraindications`` / ``usable_segment_ids`` 等字段;
- ``ParameterAgent._build_context`` 因此拿不到 ``spectral_kurtosis_recommended_band`` 与
  ``fast_kurtogram_best_band``, ``BandParameterBuilder`` 永远走第 5 层 unsafe default +
  ``requires_human=True``, 即便 LLM 上一步刚跑过 ``fast_kurtogram``;
- 这是 5/22-5/24 9 份诊断报告 envelope_spectrum 频繁触发 unsafe band 的根因.

修复后:
- 抽出 ``agents/_blackboard_summary.py:build_compact_blackboard_summary`` 共享方法;
- PoC controller 与 13 步 pipeline (``agent_runtime._build_blackboard_summary``) 都调它,
  字段 schema 完全一致.

本测试验证:
1. ``build_compact_blackboard_summary`` 从 evidence_repo 真查 spectral_kurtosis /
   fast_kurtogram 的 ``observed.recommended_band``;
2. 输出 dict 含 9 个固定 key + ``top_hypotheses``;
3. 缺数据 (blackboard=None / evidence_repo 抛错 / hypotheses=[]) 时 graceful 降级.
"""

from __future__ import annotations

from typing import Any

from agents._blackboard_summary import build_compact_blackboard_summary


# ---------------------------------------------------------------------------
# Fake records mirroring real schemas
# ---------------------------------------------------------------------------


class _FakeSession:
    def __init__(self, session_id: str = "DS_test", user_goal: str = "diagnose") -> None:
        self.session_id = session_id
        self.user_goal = user_goal


class _FakeBlackboard:
    def __init__(
        self,
        *,
        quality_state: dict[str, Any] | None = None,
        theoretical_reference_summary: dict[str, Any] | None = None,
        contraindications: list[str] | None = None,
        usable_segment_ids: list[str] | None = None,
    ) -> None:
        self.quality_state = quality_state or {}
        self.theoretical_reference_summary = theoretical_reference_summary or {}
        self.contraindications = contraindications or []
        self.usable_segment_ids = usable_segment_ids or []


class _FakeHypothesis:
    def __init__(
        self,
        name: str,
        current_score: float,
        missing_evidence: list[str] | None = None,
    ) -> None:
        self.name = name
        self.current_score = current_score
        self.missing_evidence = missing_evidence or []


class _FakeEvidence:
    def __init__(
        self,
        *,
        evidence_type: str,
        method: str,
        observed: dict[str, Any] | None = None,
    ) -> None:
        self.evidence_type = evidence_type
        self.method = method
        self.observed = observed or {}


class _FakeEvidenceRepo:
    def __init__(self, evidences: list[_FakeEvidence]) -> None:
        self._evidences = evidences

    def list_by_session(self, _session_id: str) -> list[_FakeEvidence]:
        return list(self._evidences)


class _BrokenEvidenceRepo:
    def list_by_session(self, _session_id: str):
        raise RuntimeError("simulated db outage")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_latest_recommended_bands_from_spectral_kurtosis_evidence():
    """spectral_kurtosis evidence 的 recommended_band 必须被提取."""
    session = _FakeSession()
    blackboard = _FakeBlackboard()
    evidences = [
        _FakeEvidence(
            evidence_type="spectral_kurtosis_band",
            method="spectral_kurtosis",
            observed={
                "best_band_low_hz": 3000.0,
                "best_band_high_hz": 6000.0,
                "best_score": 8.4,
                "recommended_band": {
                    "low_hz": 3000.0,
                    "high_hz": 6000.0,
                    "confidence": 0.72,
                },
            },
        )
    ]
    summary = build_compact_blackboard_summary(
        session=session,
        blackboard=blackboard,
        hypotheses=[],
        evidence_repo=_FakeEvidenceRepo(evidences),
    )
    sk = summary["latest_recommended_bands"]["spectral_kurtosis"]
    assert sk == {"low_hz": 3000.0, "high_hz": 6000.0, "confidence": 0.72, "best_score": 8.4}  # M4: 透传 best_score
    assert "fast_kurtogram" not in summary["latest_recommended_bands"]


def test_latest_recommended_bands_from_fast_kurtogram_evidence():
    """fast_kurtogram evidence 的 recommended_band 必须被提取."""
    session = _FakeSession()
    evidences = [
        _FakeEvidence(
            evidence_type="fast_kurtogram_band",
            method="fast_kurtogram",
            observed={
                "best_band_low_hz": 4000.0,
                "best_band_high_hz": 7000.0,
                "best_score": 12.3,
                "recommended_band": {
                    "low_hz": 4000.0,
                    "high_hz": 7000.0,
                    "confidence": 0.74,
                },
            },
        )
    ]
    summary = build_compact_blackboard_summary(
        session=session,
        blackboard=_FakeBlackboard(),
        hypotheses=[],
        evidence_repo=_FakeEvidenceRepo(evidences),
    )
    kg = summary["latest_recommended_bands"]["fast_kurtogram"]
    assert kg == {"low_hz": 4000.0, "high_hz": 7000.0, "confidence": 0.74, "best_score": 12.3}  # M4: 透传 best_score


def test_latest_recommended_bands_skips_other_methods():
    """非 spectral_kurtosis / fast_kurtogram 的 method 不应被收录."""
    session = _FakeSession()
    evidences = [
        _FakeEvidence(
            evidence_type="envelope_periodic_impulse",
            method="envelope_spectrum",
            observed={"top_peaks": [], "recommended_band": {"low_hz": 100.0, "high_hz": 200.0}},
        ),
        _FakeEvidence(
            evidence_type="welch_psd",
            method="welch_psd",
            observed={},
        ),
    ]
    summary = build_compact_blackboard_summary(
        session=session,
        blackboard=_FakeBlackboard(),
        hypotheses=[],
        evidence_repo=_FakeEvidenceRepo(evidences),
    )
    assert summary["latest_recommended_bands"] == {}
    # existing_evidence_types 仍记录所有类型
    assert "envelope_periodic_impulse" in summary["existing_evidence_types"]
    assert "welch_psd" in summary["existing_evidence_types"]


def test_missing_recommended_band_field_is_tolerated():
    """observed 缺 recommended_band 字段时不应崩, latest_recommended_bands 留空."""
    session = _FakeSession()
    evidences = [
        _FakeEvidence(
            evidence_type="spectral_kurtosis_band",
            method="spectral_kurtosis",
            observed={"best_score": 5.5},  # no recommended_band
        )
    ]
    summary = build_compact_blackboard_summary(
        session=session,
        blackboard=_FakeBlackboard(),
        hypotheses=[],
        evidence_repo=_FakeEvidenceRepo(evidences),
    )
    assert summary["latest_recommended_bands"] == {}


def test_evidence_repo_failure_returns_empty_bands():
    """evidence_repo.list_by_session 抛错时不应外抛, 返回空字段."""
    summary = build_compact_blackboard_summary(
        session=_FakeSession(),
        blackboard=_FakeBlackboard(),
        hypotheses=[],
        evidence_repo=_BrokenEvidenceRepo(),
    )
    assert summary["latest_recommended_bands"] == {}
    assert summary["existing_evidence_types"] == []


def test_blackboard_none_uses_defaults():
    """blackboard=None (无 blackboard 快照) 时所有 blackboard-derived 字段降级为空."""
    summary = build_compact_blackboard_summary(
        session=_FakeSession(),
        blackboard=None,
        hypotheses=[],
        evidence_repo=_FakeEvidenceRepo([]),
    )
    assert summary["quality_state"] == {}
    assert summary["theoretical_reference_summary"] == {}
    assert summary["contraindications"] == []
    assert summary["usable_segment_ids"] == []


def test_theoretical_reference_summary_aliases_mesh_frequency_to_gmf_hz():
    """旧 blackboard 只含 mesh_frequency_hz 时, controller 仍应能读到 gmf_hz."""
    summary = build_compact_blackboard_summary(
        session=_FakeSession(),
        blackboard=_FakeBlackboard(
            theoretical_reference_summary={
                "reliability": "high",
                "mesh_frequency_hz": 1234.5,
            }
        ),
        hypotheses=[],
        evidence_repo=_FakeEvidenceRepo([]),
    )
    ref = summary["theoretical_reference_summary"]
    assert ref["mesh_frequency_hz"] == 1234.5
    assert ref["gmf_hz"] == 1234.5


def test_top_hypotheses_ranked_by_score():
    """top_hypotheses 必须按 current_score 降序, 取前 3 条; missing_evidence 合并去重."""
    hypotheses = [
        _FakeHypothesis("ring_gear_local_fault", 0.42, ["envelope_periodic_impulse", "gmf_sideband"]),
        _FakeHypothesis("sun_gear_local_fault", 0.55, ["gmf_sideband", "tsa_residual"]),
        _FakeHypothesis("planet_gear_local_fault", 0.30, ["planet_tsa"]),
        _FakeHypothesis("carrier_modulation_only", 0.20, ["carrier_evidence"]),
    ]
    summary = build_compact_blackboard_summary(
        session=_FakeSession(),
        blackboard=_FakeBlackboard(),
        hypotheses=hypotheses,
        evidence_repo=_FakeEvidenceRepo([]),
    )
    top = summary["top_hypotheses"]
    assert len(top) == 3
    assert [h["name"] for h in top] == [
        "sun_gear_local_fault",
        "ring_gear_local_fault",
        "planet_gear_local_fault",
    ]
    # missing_evidence 合并 + 去重 + 保序
    me = summary["missing_evidence"]
    assert me[0] == "gmf_sideband"  # 来自 sun (top1)
    assert "tsa_residual" in me
    assert "envelope_periodic_impulse" in me
    assert "planet_tsa" in me
    # carrier 不进 top3, 其 missing 不应出现
    assert "carrier_evidence" not in me


def test_full_schema_keys_present():
    """合同测试: 返回 dict 必须包含 10 个 PR 1.5 + 1.6 规定的 key."""
    summary = build_compact_blackboard_summary(
        session=_FakeSession(),
        blackboard=_FakeBlackboard(),
        hypotheses=[],
        evidence_repo=_FakeEvidenceRepo([]),
    )
    expected_keys = {
        "user_goal",
        "quality_state",
        "theoretical_reference_summary",
        "contraindications",
        "usable_segment_ids",
        "missing_evidence",
        "existing_evidence_types",
        "latest_recommended_bands",
        "session_id",
        "top_hypotheses",
    }
    assert set(summary.keys()) >= expected_keys
