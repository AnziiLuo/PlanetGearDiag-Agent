"""LLM可见性缺口分析.md 修法 A-F 的单元/集成测试。

覆盖:
- 修法 A: call_skill observation 字段感知压缩 (判别字段保留 + 预算) 与核心链 pin;
- 修法 B/F: append-only 全量历史、稳定前缀/动态尾部、老化降采样批量触发;
- 修法 C: read_blackboard.observed_digest 与 read_evidence 工具;
- 修法 D: digest 的 [core chain facts] 块;
- 修法 E: inspect_spectrum 的 available 清单与 skill_name 解析。

不跑真实 LLM (provider_name='mock')。pytest 串行运行 (项目约定)。
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from agents.agentic_controller import AgenticController
from app.dependencies import get_skill_registry
from core.ids import new_agent_run_id, new_session_id
from data.storage.local_store import LocalObjectStore
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.session_repository import SessionRepository
from db.repositories.tool_call_repository import ToolCallRepository
from schemas.evidence_schema import EvidenceObject


def _make_controller(db_session, session_id: str, object_store=None, max_steps: int = 40) -> AgenticController:
    return AgenticController(
        db=db_session,
        registry=get_skill_registry(),
        object_store=object_store,
        agent_run_id=new_agent_run_id(),
        session_id=session_id,
        user_goal="test goal",
        max_steps=max_steps,
        provider_name="mock",
        log_path=None,
        persist_raw=False,
    )


def _make_session(db_session) -> str:
    session_id = new_session_id()
    SessionRepository(db_session).create(
        session_id=session_id,
        asset_id="ASSET_TEST",
        signal_ids=[],
        user_goal="test",
        blackboard_initialized=False,
    )
    return session_id


def _mk_evidence(session_id: str, eid: str, method: str, evidence_type: str, observed: dict) -> EvidenceObject:
    return EvidenceObject(
        evidence_id=eid,
        session_id=session_id,
        evidence_type=evidence_type,
        method=method,
        confidence_hint=0.7,
        observed=observed,
    )


# ---------------------------------------------------------------------------
# 修法 A: 字段感知压缩
# ---------------------------------------------------------------------------


def _gmf_observation() -> dict:
    """合成 gmf_sideband_detector 的 call_skill observation (含大 payload)。"""
    per_spacing = [
        {
            "spacing_name": name,
            "spacing_hz": hz,
            "reliability": "high",
            "sideband_count": 9,
            "symmetry_score": 0.9,
            "combined_score": score,
            "asymmetry_score": 0.63,
            "sideband_energy_ratio": 12.1,
            "left_amplitude_sum": 245.8,
            "right_amplitude_sum": 748.2,
            "requested_tolerance_hz": 0.097,
            "effective_tolerance_hz": 2.45,
            "matched_sidebands": [
                {"order": k, "side": "left", "target_hz": 510.0, "matched_peak_hz": 510.5, "amplitude": 97.5}
                for k in range(9)
            ],
            "evidence_quality": "strong",
        }
        for name, hz, score in [
            ("carrier_frequency", 4.857, 0.9),
            ("planet_spin_frequency_abs", 9.44, 0.6),
            ("planet_local_fault", 14.30, 0.2),
            ("sun_local_fault", 60.57, 0.1),
            ("sun_relative_to_carrier", 15.14, 0.2),
            ("planet_pass_frequency", 19.43, 0.4),
            ("ring_local_fault", 19.43, 0.3),
            ("other", 2.0, 0.0),
        ]
    ]
    observed = {
        "center_name": "GMF",
        "center_hz": 514.857,
        "scanned_center_count": 5,
        "best_spacing_name": "carrier_frequency",
        "best_spacing_hz": 4.857,
        "frequency_resolution_hz": 0.076,
        "parameter_warnings": ["w1", "w2", "w3"],
        "per_center": [
            {
                "center_name": f"GMF_{i}x",
                "center_l": i,
                "center_hz": 514.857 * i,
                "best_spacing_name": "carrier_frequency",
                "best_combined_score": round(0.9 / i, 3),
                "best_sideband_energy_ratio": round(12.1 / i, 3),
                "best_sideband_count": 9,
            }
            for i in range(1, 6)
        ],
        "per_spacing": per_spacing,
        "peak_detection": {"domain": "welch_psd", "raw_peak_count": 27},
    }
    return {
        "status": "success",
        "tool_call_id": "TC_TEST_1",
        "evidence_ids": ["EV_TEST_1"],
        "new_evidences": [
            {
                "evidence_id": "EV_TEST_1",
                "evidence_type": "gmf_sideband_pattern",
                "method": "gmf_sideband_detector",
                "confidence_hint": 0.85,
                "supports": [{"hypothesis": "mesh_related_modulation_observed", "support_strength": 0.4}],
                "limitations": ["lim1", "lim2", "lim3"],
                "observed": observed,
            }
        ],
        "params_used": {"nperseg": 262144},
        "hint": "h" * 300,
    }


def test_field_aware_compaction_keeps_per_spacing_within_budget():
    """gmf 的 per_spacing 全表 (含 planet_local/sun_local) 必须在压缩后可见, 预算 ≤4.5KB。"""
    text = AgenticController._compact_call_skill_observation(_gmf_observation())
    assert len(text) <= 4500
    payload = json.loads(text)
    obs = payload["new_evidences"][0]["observed"]
    spacing_names = {r["spacing_name"] for r in obs["per_spacing"]}
    # 判别性间距 (构件特征) 不能被截断丢弃 —— 这是本次修法的核心验收点
    assert {"carrier_frequency", "planet_local_fault", "sun_local_fault"} <= spacing_names
    # matched_sidebands 明细降维成计数
    assert "matched_peak_hz" not in text
    assert obs["per_spacing"][0]["matched_sideband_count"] == 9


def test_field_aware_compaction_envelope_keeps_matched_reference():
    """envelope 的 top_peaks 必须保留 matched_reference / relative_error, 丢 peak_detection 细节。"""
    observation = {
        "status": "success",
        "tool_call_id": "TC_TEST_2",
        "evidence_ids": ["EV_TEST_2"],
        "new_evidences": [
            {
                "evidence_id": "EV_TEST_2",
                "evidence_type": "envelope_periodic_impulse",
                "method": "envelope_spectrum",
                "confidence_hint": 0.6,
                "supports": [],
                "limitations": [],
                "observed": {
                    "selected_band": [4.88, 14.65],
                    "squared": False,
                    "matched_reference_count": 7,
                    "band_source": "fast_kurtogram",
                    "band_confidence": 0.74,
                    "band_role": "degenerate_low_frequency",
                    "top_peaks": [
                        {
                            "x_value": 4.867 * (i + 1),
                            "amplitude": 0.01 / (i + 1),
                            "prominence": 0.005,
                            "matched_reference": "carrier_frequency" if i == 0 else None,
                            "relative_error": 0.002,
                            "matched_reference_hz": 4.857,
                            "matched_reference_kind": "sideband",
                            "match_tolerance_hz": 0.1,
                            "match_quality": "good",
                            "ambiguous_with": None,
                            "source_skill": "envelope_spectrum",
                        }
                        for i in range(13)
                    ],
                    "family_summary": [
                        {
                            "name": "planet_local_fault",
                            "spacing_hz": 14.3,
                            "harmonics_found": [1, 2, 3, 4, 5],
                            "amplitudes": [0.1] * 5,
                            "family_completeness": 5,
                            "shape": "monotonic_decay",
                            "amplitude_floor": 1e-7,
                            "resolvability": "ok",
                        }
                    ],
                    "peak_detection": {"domain": "envelope_spectrum", "returned_peak_count": 13, "y_max": 0.0095},
                },
            }
        ],
        "params_used": {},
        "hint": None,
    }
    text = AgenticController._compact_call_skill_observation(observation)
    assert len(text) <= 4500
    payload = json.loads(text)
    obs = payload["new_evidences"][0]["observed"]
    assert obs["top_peaks"][0]["matched_reference"] == "carrier_frequency"
    assert obs["family_summary"][0]["shape"] == "monotonic_decay"
    assert "y_max" not in text  # peak_detection 细节被砍
    assert obs["returned_peak_count"] == 13  # 但峰计数保留


def test_non_field_aware_skill_keeps_default_budget():
    """未注册 method 走通用降维 + 1.5KB 预算。"""
    observation = {
        "status": "success",
        "tool_call_id": "TC_TEST_3",
        "evidence_ids": ["EV_TEST_3"],
        "new_evidences": [
            {
                "evidence_id": "EV_TEST_3",
                "evidence_type": "statistical_features_summary",
                "method": "statistical_features",
                "confidence_hint": 0.5,
                "supports": [],
                "limitations": [],
                "observed": {"rms": 1.0, "kurtosis": 3.0, "long_list": list(range(500)), "text": "x" * 500},
            }
        ],
        "params_used": {},
        "hint": None,
    }
    text = AgenticController._compact_call_skill_observation(observation)
    assert len(text) <= 2000
    assert '"kurtosis": 3.0' in text


# ---------------------------------------------------------------------------
# 修法 B/F: append-only 全量历史 + 稳定前缀 + pin/降采样
# ---------------------------------------------------------------------------


def _seed_history(controller: AgenticController, llm_steps: int) -> None:
    for i in range(6):
        controller._record_step(
            step_index=0,
            thought=f"[deterministic core chain {i + 1}/6] 固定覆盖链, 非 LLM 决策",
            action={"name": "call_skill", "args": {"name": f"core_skill_{i}", "core_chain": True}},
            observation={"status": "success", "tool_call_id": f"TC_CORE_{i}", "evidence_ids": [f"EV_CORE_{i}"]},
            latency_ms=0,
            raw_llm_output="",
        )
    for s in range(1, llm_steps + 1):
        name = "read_blackboard" if s % 3 == 0 else "note_finding"
        controller._record_step(
            step_index=s,
            thought=f"step-{s} thought " + "x" * 300,
            action={"name": name, "args": {}},
            observation={"status": "ok", "detail": f"obs-{s}"},
            latency_ms=0,
            raw_llm_output="",
        )


def test_full_history_no_eviction_and_core_chain_pinned(db_session):
    """全量历史: 所有 step 都在 prompt 里; 核心链 6 条永在且含 [step 0] 块。"""
    session_id = _make_session(db_session)
    controller = _make_controller(db_session, session_id)
    _seed_history(controller, llm_steps=20)
    prompt = controller._render_user_prompt(21)
    # 旧实现 12 步滑窗下 step 1-8 会被逐出; 现在必须全在
    for s in range(1, 21):
        assert f"[step {s}]" in prompt, f"step {s} 被逐出了历史"
    assert prompt.count("[step 0]") == 6
    assert "core_skill_0" in prompt and "core_skill_5" in prompt


def test_prompt_stable_prefix_and_dynamic_tail(db_session):
    """稳定前缀: 第 N 步 prompt 的历史块必须是第 N+1 步的字节级前缀; 动态内容在尾部。"""
    session_id = _make_session(db_session)
    controller = _make_controller(db_session, session_id)
    _seed_history(controller, llm_steps=5)
    p6 = controller._render_user_prompt(6)
    sep = AgenticController._TAIL_SEPARATOR
    assert sep in p6
    prefix6 = p6.split(sep)[0]
    # step 计数 / 预算 / digest 必须都在尾部
    assert "现在是 step 6" in p6.split(sep)[1]
    assert "现在是 step" not in prefix6
    assert "[预算]" not in prefix6
    # 追加一步后, 上一步的前缀必须原样保留 (append-only 字节稳定)
    controller._record_step(
        step_index=6,
        thought="new step",
        action={"name": "note_finding", "args": {}},
        observation={"status": "ok"},
        latency_ms=0,
        raw_llm_output="",
    )
    p7 = controller._render_user_prompt(7)
    assert p7.startswith(prefix6), "历史前缀被改写 —— 会打碎后端前缀缓存"


def test_aging_compaction_batched_and_pin(db_session):
    """老化降采样: 距当前 >24 步且攒够 12 条才批量触发; step 0 (核心链) 永不降采样。"""
    session_id = _make_session(db_session)
    controller = _make_controller(db_session, session_id, max_steps=60)
    _seed_history(controller, llm_steps=30)
    # step 31 时: age>24 的是 step 1-6 (6 条 < 12) → 不触发
    controller._render_user_prompt(31)
    assert not any(h.get("_compacted") for h in controller.history)
    # step 40 时: age>24 的是 step 1-15 (15 条 ≥ 12) → 批量触发
    prompt = controller._render_user_prompt(40)
    compacted = [h for h in controller.history if h.get("_compacted")]
    assert len(compacted) >= 12
    assert all(h["step_index"] != 0 for h in compacted), "核心链 entry 不得降采样"
    # read_blackboard 的旧 obs 一行化
    assert "历史快照已压缩" in prompt
    # 核心链 obs 完整保留
    assert "TC_CORE_0" in prompt


# ---------------------------------------------------------------------------
# 修法 C: observed_digest + read_evidence
# ---------------------------------------------------------------------------


def test_blackboard_evidence_has_observed_digest(db_session):
    session_id = _make_session(db_session)
    EvidenceRepository(db_session).create_many(
        [
            _mk_evidence(
                session_id,
                "EV_SR_1",
                "speed_refiner",
                "speed_refinement",
                {"refined_speed_scale": 1.001167, "delta_percent": 0.1167, "quality": "ok"},
            )
        ]
    )
    controller = _make_controller(db_session, session_id)
    bb = controller._tool_read_blackboard()
    entry = next(e for e in bb["evidences"] if e["evidence_id"] == "EV_SR_1")
    assert "δ=0.1167%" in entry["observed_digest"]
    assert "quality=ok" in entry["observed_digest"]


def test_read_evidence_tool_roundtrip(db_session):
    session_id = _make_session(db_session)
    EvidenceRepository(db_session).create_many(
        [
            _mk_evidence(
                session_id,
                "EV_RC_1",
                "sideband_rule_checker",
                "phasing_rule_violation",
                {
                    "violation_energy_ratio": 0.71,
                    "classified_line_count": 113,
                    "phasing_type": "sequential",
                    "top_violations": [{"frequency_hz": 520.3, "amplitude": 514.3, "l": 1, "m": 1, "compliant": False}],
                    "per_center": [{"l": 1, "lines": [{"frequency_hz": 520.3, "m": 1, "amplitude": 514.3, "compliant": False}] * 40}],
                },
            )
        ]
    )
    controller = _make_controller(db_session, session_id)
    out = controller._dispatch("read_evidence", {"evidence_id": "EV_RC_1"}, step_index=1)
    assert out["status"] == "ok"
    assert out["observed"]["violation_energy_ratio"] == 0.71
    assert out["observed"]["top_violations"][0]["m"] == 1
    # per_center 明细降维为计数
    assert out["observed"]["per_center_line_counts"] == {"1": 40}
    # 未知 id
    missing = controller._dispatch("read_evidence", {"evidence_id": "EV_NOPE"}, step_index=2)
    assert missing["status"] == "not_found"
    # 缺参
    bad = controller._dispatch("read_evidence", {}, step_index=3)
    assert bad["status"] == "validation_error"


def test_read_evidence_registered_in_tool_schemas():
    from agents._controller_tool_schemas import CONTROLLER_TOOL_NAMES

    assert "read_evidence" in CONTROLLER_TOOL_NAMES


# ---------------------------------------------------------------------------
# P2-1 (前端修改建议 §五): 消息协议携带 observation_compact
# ---------------------------------------------------------------------------


def test_observation_for_message_call_skill_compact_and_bounded():
    obs = _gmf_observation()
    out = AgenticController._observation_for_message("call_skill", obs)
    assert out is not None
    assert out["evidence_ids"] == ["EV_TEST_1"]
    ev = out["evidences"][0]
    assert ev["method"] == "gmf_sideband_detector"
    spacing_names = {r["spacing_name"] for r in ev["observed"]["per_spacing"]}
    assert {"carrier_frequency", "planet_local_fault"} <= spacing_names
    assert len(json.dumps(out, ensure_ascii=False)) <= 8000


def test_observation_for_message_other_actions():
    rag = AgenticController._observation_for_message(
        "query_rag", {"status": "ok", "rag_anchor": "RAG_CLAIM::x", "answer_text": "a" * 900}
    )
    assert rag is not None and len(rag["answer_preview"]) <= 401
    bb = AgenticController._observation_for_message("read_blackboard", {"status": "ok", "big": "x" * 9999})
    assert bb == {"status": "ok"}
    huge = AgenticController._observation_for_message("run_critic", {"status": "ok", "blob": "y" * 9999})
    assert huge == {"status": "ok", "_truncated": True}


def test_record_step_message_content_contains_observation_compact(db_session):
    session_id = _make_session(db_session)
    controller = _make_controller(db_session, session_id)
    controller._record_step(
        step_index=1,
        thought="t",
        action={"name": "call_skill", "args": {"name": "speed_refiner"}},
        observation={
            "status": "success",
            "tool_call_id": "TC_X",
            "evidence_ids": ["EV_X"],
            "new_evidences": [
                {
                    "evidence_id": "EV_X",
                    "evidence_type": "speed_refinement",
                    "method": "speed_refiner",
                    "confidence_hint": 0.7,
                    "supports": [],
                    "observed": {"delta_percent": 0.1167, "quality": "ok"},
                }
            ],
        },
        latency_ms=1,
        raw_llm_output="",
    )
    from db.repositories.agent_message_repository import AgentMessageRepository

    msgs = AgentMessageRepository(db_session).list_by_run(controller.agent_run_id)
    assert msgs, "message not persisted"
    content = json.loads(msgs[-1].content)
    oc = content["observation_compact"]
    assert oc["evidences"][0]["observed"]["delta_percent"] == 0.1167


# ---------------------------------------------------------------------------
# 修法 D: digest 的 core chain facts 块
# ---------------------------------------------------------------------------


def test_core_chain_facts_in_digest(db_session):
    session_id = _make_session(db_session)
    EvidenceRepository(db_session).create_many(
        [
            _mk_evidence(
                session_id,
                "EV_SR_2",
                "speed_refiner",
                "speed_refinement",
                {"refined_speed_scale": 1.001167, "delta_percent": 0.1167, "quality": "ok"},
            ),
            _mk_evidence(
                session_id,
                "EV_KG_1",
                "fast_kurtogram",
                "fast_kurtogram_band",
                {
                    "best_band_low_hz": 4.8828,
                    "best_band_high_hz": 14.6484,
                    "best_score": 3.531,
                    "recommended_band": {"low_hz": 4.8828, "high_hz": 14.6484, "confidence": 0.74},
                },
            ),
            _mk_evidence(
                session_id,
                "EV_RC_2",
                "sideband_rule_checker",
                "phasing_rule_violation",
                {
                    "violation_energy_ratio": 0.71,
                    "classified_line_count": 113,
                    "phasing_type": "sequential",
                    "top_violations": [{"frequency_hz": 520.3, "amplitude": 514.3, "l": 1, "m": 1, "compliant": False}],
                },
            ),
        ]
    )
    controller = _make_controller(db_session, session_id)
    facts = controller._build_core_chain_facts()
    assert "δ=0.1167%" in facts
    assert "4.883–14.65 Hz" in facts or "4.883" in facts
    assert "violation_ratio=0.71" in facts
    digest = controller._build_session_digest()
    assert "[core chain facts]" in digest
    # facts 在假设分数块之前 (先事实后排序)
    if "[session digest]" in digest:
        assert digest.index("[core chain facts]") < digest.index("[session digest]")


# ---------------------------------------------------------------------------
# 修法 E: inspect_spectrum 加固
# ---------------------------------------------------------------------------


@pytest.fixture()
def offload_env(db_session, tmp_path):
    """建 session + 一个有 offload npz 的 tool_call + 一个没有的。"""
    session_id = _make_session(db_session)
    store = LocalObjectStore(root=str(tmp_path / "objstore"))
    repo = ToolCallRepository(db_session)
    repo.create_running("TC_HAS_NPZ", session_id, "envelope_spectrum", "q", {})
    repo.mark_success("TC_HAS_NPZ", {})
    repo.create_running("TC_NO_NPZ", session_id, "sideband_rule_checker", "q", {})
    repo.mark_success("TC_NO_NPZ", {})
    npz_dir = store.root / "_tool_outputs"
    npz_dir.mkdir(parents=True, exist_ok=True)
    freqs = np.linspace(0.0, 100.0, 2001)
    amps = np.ones_like(freqs)
    amps[286] = 50.0  # 14.30 Hz 处一根峰
    np.savez_compressed(npz_dir / "TC_HAS_NPZ.npz", **{"envelope.x_values": freqs, "envelope.y_values": amps})
    controller = _make_controller(db_session, session_id, object_store=store)
    return controller


def test_inspect_spectrum_not_found_lists_available(offload_env):
    out = offload_env._tool_inspect_spectrum({"tool_call_id": "TC_NO_NPZ"})
    assert out["status"] == "not_found"
    available = out["available"]
    assert any(a["tool_call_id"] == "TC_HAS_NPZ" and a["skill"] == "envelope_spectrum" for a in available)


def test_inspect_spectrum_resolves_by_skill_name(offload_env):
    out = offload_env._tool_inspect_spectrum(
        {"skill_name": "envelope_spectrum", "x_min_hz": 0, "x_max_hz": 80, "top_n": 5, "ref_grid": [14.3, 28.6]}
    )
    assert out["status"] == "ok", out
    assert out["tool_call_id"] == "TC_HAS_NPZ"
    top = out["top_peaks"][0]
    assert abs(top["frequency_hz"] - 14.3) < 0.1
    assert top["nearest_ref_hz"] == 14.3


def test_inspect_spectrum_skill_name_without_npz_returns_available(offload_env):
    out = offload_env._tool_inspect_spectrum({"skill_name": "sideband_rule_checker"})
    assert out["status"] == "not_found"
    assert any(a["tool_call_id"] == "TC_HAS_NPZ" for a in out["available"])
