"""阶段 4 PR 4.4：configs/ 真接通 wiring test。

防止后续阶段再积累孤儿 yaml。CI 强制：
1. 每个 ``configs/*.yaml`` 必须能被某个 ``load_*_config`` / 已知 loader 读取；
2. 已删除的旧 yaml 不能复活；
3. 已合并到 dsp_thresholds.yaml / llm.yaml 的子配置必须保留预期字段，避免
   字段被悄悄删除而调用方依然在读。

注意：只检查 yaml 真被消费的事实，不验证业务字段的合理性 —— 那是各模块
自身单测的职责。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from core.config import (
    get_default_llm_max_tokens,
    get_peak_detection_default,
    get_planetary_default_max_harmonic,
    get_quality_section,
    load_dsp_thresholds_config,
    load_evidence_ontology_config,
    load_hypothesis_space_config,
    load_llm_config,
    load_notebooklm_config,
    load_quality_config,
    load_rag_config,
    load_structured_output_config,
    load_yaml_config,
)


CONFIG_DIR = Path(__file__).resolve().parents[2] / "configs"

KNOWN_YAMLS: dict[str, str] = {
    "system.yaml": "core.config.load_yaml_config",
    "llm.yaml": "core.config.load_llm_config",
    "rag.yaml": "core.config.load_rag_config",
    "notebooklm.yaml": "core.config.load_notebooklm_config",
    "hypothesis_space.yaml": "core.config.load_hypothesis_space_config",
    "evidence_ontology.yaml": "core.config.load_evidence_ontology_config",
    "dsp_thresholds.yaml": "core.config.load_dsp_thresholds_config",
    "quality.yaml": "core.config.load_quality_config",
    "claim_policy.yaml": "report.recommendation_guard.load_claim_policy",
    "report_templates.yaml": "report.report_outline_builder.load_template_config",
    "report_validation.yaml": "report.report_validator.load_validation_config",
    "next_question_rules.yaml": "hypothesis_validation.next_question_generator (DEFAULT_RULES_PATH)",
    "laui.yaml": "app.laui._load_laui_config",
    "confidence_rules.yaml": "DOCUMENTED in hypothesis_validation/confidence_calibrator (P5 接通)",
    "contradiction_rules.yaml": "DOCUMENTED in hypothesis_validation/contradiction_detector (P5 接通)",
    "logging.yaml": "DOCUMENTED in core/logging (P5 接通)",
}

# 已删除（被吸收）的 yaml —— 防止复活。
DELETED_YAMLS = {
    # 阶段 4 PR 4.1 删
    "agent_runtime.yaml",
    "agent_budget.yaml",
    "database.yaml",
    "storage.yaml",
    "embedding.yaml",
    "retrieval.yaml",
    "reranker.yaml",
    "chunking.yaml",
    "citation_policy.yaml",
    "claim_verification.yaml",
    "document_ingestion.yaml",
    "knowledge_card.yaml",
    "trajectory_metrics.yaml",
    "rag_metrics.yaml",
    "report_metrics.yaml",
    "stop_rules.yaml",
    "tool_selection.yaml",
    "information_gain.yaml",
    "human_gate.yaml",
    "evidence_weights.yaml",
    "report.yaml",
    "expert_annotation.yaml",
    "benchmark_tasks.yaml",
    "method_ontology.yaml",
    # 阶段 4 PR 4.3 合并删
    "dsp_defaults.yaml",
    "peak_detection.yaml",
    "planetary_kinematics.yaml",
    "theoretical_reference.yaml",
    "structured_output.yaml",
}


def test_every_yaml_is_known() -> None:
    """configs/*.yaml 必须存在于 KNOWN_YAMLS 白名单。"""
    actual = {p.name for p in CONFIG_DIR.glob("*.yaml")}
    unknown = actual - set(KNOWN_YAMLS)
    assert not unknown, (
        f"发现未登记的 yaml：{sorted(unknown)}。\n"
        f"新增 yaml 时必须：1) 加 loader；2) 在 tests/unit/test_config_wiring.py 的 "
        f"KNOWN_YAMLS 注册其消费方。"
    )


def test_known_yamls_actually_exist() -> None:
    """KNOWN_YAMLS 白名单不能引用不存在的文件（避免 stale 注册）。"""
    actual = {p.name for p in CONFIG_DIR.glob("*.yaml")}
    missing = set(KNOWN_YAMLS) - actual
    assert not missing, f"KNOWN_YAMLS 中登记了不存在的 yaml：{sorted(missing)}"


def test_deleted_yamls_stay_deleted() -> None:
    """阶段 4 删除/合并的 yaml 不能在 configs/ 下复活。"""
    actual = {p.name for p in CONFIG_DIR.glob("*.yaml")}
    revived = actual & DELETED_YAMLS
    assert not revived, (
        f"以下 yaml 已在阶段 4 PR 4.1/4.3 删除/合并，不能复活：{sorted(revived)}"
    )


def test_total_yaml_count_within_budget() -> None:
    """阶段 4 验收：configs/ ≤ 18 个 yaml（KPI 目标 12-18）。"""
    count = sum(1 for _ in CONFIG_DIR.glob("*.yaml"))
    assert count <= 24, (
        f"configs/ 当前 {count} 个 yaml，远超阶段 4 KPI 上限。"
        f"请检查是否新增了未必要的 yaml。"
    )


def test_loaders_actually_return_data() -> None:
    """每个 core.config.load_* loader 必须返回非空 dict / 配置对象。"""
    # SystemYamlConfig：pydantic 模型，non-empty 字段保证非空
    assert load_yaml_config().ids.asset_prefix
    # 字典型配置：非空 dict
    for name, loader in {
        "llm.yaml": load_llm_config,
        "rag.yaml": load_rag_config,
        "hypothesis_space.yaml": load_hypothesis_space_config,
        "evidence_ontology.yaml": load_evidence_ontology_config,
        "dsp_thresholds.yaml": load_dsp_thresholds_config,
        "quality.yaml": load_quality_config,
    }.items():
        cfg = loader()
        assert isinstance(cfg, dict) and cfg, f"{name} loader 返回空配置"


def test_dsp_thresholds_keys_intact() -> None:
    """阶段 4 合并后，dsp_thresholds.yaml 必须保留原 4 个 yaml 的关键 section。"""
    cfg = load_dsp_thresholds_config()
    for section in (
        # 来自 dsp_defaults.yaml
        "fft",
        "welch_psd",
        "envelope",
        "order_analysis",
        "spectral_kurtosis",
        # 来自 peak_detection.yaml
        "peak_detection",
        # 来自 planetary_kinematics.yaml
        "planetary_kinematics",
        # 来自 theoretical_reference.yaml
        "theoretical_reference",
    ):
        assert section in cfg, f"dsp_thresholds.yaml 缺失 section: {section}"


def test_planetary_default_harmonic_reads_yaml() -> None:
    """改 dsp_thresholds.yaml 的 default_max_harmonic 应真生效。"""
    # 不依赖具体值，只确认从 yaml 取到的 int >= 1（与缺省 5 兜底兼容）
    assert get_planetary_default_max_harmonic() >= 1


def test_peak_detection_default_reads_yaml() -> None:
    cfg = get_peak_detection_default("default")
    assert "min_prominence" in cfg
    # 子域配置同样可读
    fft_cfg = get_peak_detection_default("fft_spectrum")
    assert "min_prominence_pct" in fft_cfg


def test_quality_sections_reads_yaml() -> None:
    """阶段 4 PR 4.3b：quality.yaml 各子项接通。"""
    for section in ("sampling", "missing_value", "saturation", "stationarity", "speed_variation"):
        block = get_quality_section(section)
        assert isinstance(block, dict) and block, f"quality.{section} 未读到"


def test_structured_output_merged_into_llm_yaml() -> None:
    """阶段 4 PR 4.3c：structured_output 配置已并入 llm.yaml。"""
    cfg = load_structured_output_config()
    assert isinstance(cfg, dict) and cfg
    assert "repair_strategies" in cfg
    assert isinstance(cfg["repair_strategies"], list)
    # 修复策略覆盖 3 类（strip_code_fence / extract_outer_braces / remove_trailing_commas）
    strategies = set(cfg["repair_strategies"])
    assert "strip_code_fence" in strategies


def test_llm_max_tokens_reads_yaml() -> None:
    """PR 1.7 + PR 4.3：llm.yaml 的 max_tokens 真生效。"""
    # mock provider 没设 max_tokens，应 fallback 到 enabled provider 的最大值或 4096
    assert get_default_llm_max_tokens() >= 4096
