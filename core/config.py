"""阶段 1 的统一配置入口。

约定
----
* 应用层默认值在 ``Settings`` 中给出（见下方），可以被项目根目录的 ``.env`` 覆盖；
* YAML 默认值集中在 ``configs/*.yaml``，``load_yaml_config`` / ``load_*_config`` 只做
  *读 + pydantic 校验*，不写文件；
* 所有 loader 都套了 ``functools.lru_cache``，进程内只解析一次；阶段 1 的测试通过
  在 ``tests/conftest.py`` 重置数据库 + 对象存储就行，不需要清空 lru_cache。

新增 YAML 文件的步骤：
1. 在 ``configs/`` 下放新的 yaml；
2. 在本文件加 ``load_xxx_config`` —— 复用 ``_load_yaml_dict`` 即可；
3. 业务模块**只**通过 loader 读取，避免直接 ``yaml.safe_load``。
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppConfig(BaseModel):
    name: str
    env: str
    host: str
    port: int


class StorageConfig(BaseModel):
    object_store_root: str
    artifact_root: str


class SkillConfig(BaseModel):
    default_timeout_sec: int


class IdPrefixConfig(BaseModel):
    """全部业务 ID 的前缀字符串。

    阶段 1 真正用到的只有前 6-8 项（asset / signal / session / tool_call /
    evidence / artifact / hypothesis）；后续阶段新增的字段都给了**默认值**，
    这样老 ``configs/system.yaml`` 缺字段也能正常加载，避免 git checkout 旧分支
    后启动失败。
    """

    asset_prefix: str
    signal_prefix: str
    session_prefix: str
    tool_call_prefix: str
    evidence_prefix: str
    reference_prefix: str
    quality_report_prefix: str
    segment_prefix: str
    tachometer_prefix: str
    analysis_result_prefix: str
    peak_table_prefix: str
    artifact_prefix: str
    hypothesis_prefix: str
    edge_prefix: str
    contradiction_prefix: str
    agent_run_prefix: str
    agent_step_prefix: str
    agent_message_prefix: str
    tool_decision_prefix: str
    parameter_plan_prefix: str
    validation_record_prefix: str
    human_gate_prefix: str
    document_prefix: str = "DOC"
    chunk_prefix: str = "CHUNK"
    knowledge_card_prefix: str = "CARD"
    embedding_prefix: str = "EMB"
    retrieval_query_prefix: str = "RQ"
    retrieval_result_prefix: str = "RR"
    rag_claim_prefix: str = "RAGC"
    citation_prefix: str = "CIT"
    claim_verification_prefix: str = "VER"
    rag_step_prefix: str = "RSTEP"
    report_prefix: str = "REPORT"
    report_section_prefix: str = "RSEC"
    report_claim_prefix: str = "RCLAIM"
    report_validation_prefix: str = "RVAL"
    report_validation_issue_prefix: str = "RISSUE"
    report_export_prefix: str = "REXP"
    review_prefix: str = "REV"
    review_comment_prefix: str = "RCMT"
    report_audit_prefix: str = "RAUD"
    benchmark_dataset_prefix: str = "GBSET"
    benchmark_task_prefix: str = "GBTASK"
    expert_trajectory_prefix: str = "EXPT"
    evaluation_run_prefix: str = "EVAL"
    task_metric_result_prefix: str = "TMETRIC"
    aggregate_metric_result_prefix: str = "AMETRIC"
    baseline_result_prefix: str = "BLRES"
    ablation_result_prefix: str = "ABLRES"
    error_case_prefix: str = "ERR"
    expert_annotation_prefix: str = "ANNOT"
    leaderboard_entry_prefix: str = "LBE"


class SystemYamlConfig(BaseModel):
    app: AppConfig
    storage: StorageConfig
    skills: SkillConfig
    ids: IdPrefixConfig


class Settings(BaseSettings):
    """与部署环境相关的 *运行时* 设置（``.env`` 控制）。

    * ``database_url`` 默认 SQLite，便于 CI / 本地零依赖运行；生产部署用 Postgres
      时通过 ``.env`` 设置 ``DATABASE_URL`` 即可；
    * ``object_store_root`` / ``artifact_root`` 用相对路径，便于 docker / 多环境共享；
    * ``log_level`` 与 ``configs/logging.yaml`` 的 ``default_level`` 互为补充：
      .env 优先，方便临时调试。
    """

    app_name: str = "PlanetGearDiag-Agent"
    app_env: str = "dev"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    database_url: str = "sqlite:///./stage1.db"
    object_store_root: str = "./object_store"
    artifact_root: str = "./artifacts"
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache(maxsize=1)
def load_yaml_config(path: str = "configs/system.yaml") -> SystemYamlConfig:
    with Path(path).open("r", encoding="utf-8") as f:
        content: dict[str, Any] = yaml.safe_load(f)
    return SystemYamlConfig.model_validate(content)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def _load_yaml_dict(path: str) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@lru_cache(maxsize=1)
def load_rag_config(path: str = "configs/rag.yaml") -> dict[str, Any]:
    """阶段六 b:加载 ``configs/rag.yaml``。

    用法:在 ``RAGFactory`` 构造时调用,读取 ``backend.type`` 决定走 local / notebooklm。
    缺省字段由 ``rag.backends.factory._resolve_backend_type`` 兜底为 ``local``。
    """
    return _load_yaml_dict(path)


@lru_cache(maxsize=1)
def load_notebooklm_config(path: str = "configs/notebooklm.yaml") -> dict[str, Any]:
    """阶段六 b:加载 ``configs/notebooklm.yaml``。

    仅当 ``backend.type=notebooklm`` 时被读取;缺失文件返回 ``{}``。
    """
    try:
        return _load_yaml_dict(path)
    except FileNotFoundError:
        return {}


@lru_cache(maxsize=1)
def load_llm_config(path: str = "configs/llm.yaml") -> dict[str, Any]:
    """PR 1.7: 加载 ``configs/llm.yaml``。

    仅做 *读 + 默认值兜底*；详细 schema 校验留到收敛阶段。``max_tokens`` /
    ``temperature`` / ``default_provider`` 等字段被 ``LLMGenerateRequest``
    与 ``llm.providers`` 在请求构造时读取。
    """
    try:
        return _load_yaml_dict(path)
    except FileNotFoundError:
        return {}


def get_default_llm_max_tokens(provider: str | None = None) -> int:
    """返回当前 provider 的 ``max_tokens`` 配置。

    PR 1.7 修复：``configs/llm.yaml`` 写 4096 但代码不读，``LLMGenerateRequest``
    默认是 512——Anthropic Claude 等长输出 provider 直接被截断 → JSON 解析失败 →
    fallback 到 rule-based 决策。本函数让默认值真读 yaml。

    缺省 / 解析失败 → 4096 兜底（与 yaml 默认一致，避免 512 截断回归）。
    """
    cfg = load_llm_config()
    if not isinstance(cfg, dict):
        return 4096
    providers = cfg.get("providers") or {}
    if provider is None:
        provider = cfg.get("default_provider") or "mock"
    provider_cfg = providers.get(str(provider).lower()) if isinstance(providers, dict) else None
    if isinstance(provider_cfg, dict) and provider_cfg.get("max_tokens") is not None:
        try:
            return int(provider_cfg["max_tokens"])
        except (TypeError, ValueError):
            pass
    # 兜底：在所有 enabled provider 中取最大 max_tokens；若都没配，4096
    if isinstance(providers, dict):
        candidates = [
            int(v.get("max_tokens"))
            for v in providers.values()
            if isinstance(v, dict) and v.get("max_tokens") is not None
        ]
        if candidates:
            return max(candidates)
    return 4096


def get_default_llm_temperature(provider: str | None = None) -> float:
    cfg = load_llm_config()
    if not isinstance(cfg, dict):
        return 0.0
    providers = cfg.get("providers") or {}
    if provider is None:
        provider = cfg.get("default_provider") or "mock"
    provider_cfg = providers.get(str(provider).lower()) if isinstance(providers, dict) else None
    if isinstance(provider_cfg, dict) and provider_cfg.get("temperature") is not None:
        try:
            return float(provider_cfg["temperature"])
        except (TypeError, ValueError):
            pass
    return 0.0


def load_structured_output_config() -> dict[str, Any]:
    """阶段四 PR 4.3：读取 LLM 结构化输出配置。

    原 ``configs/structured_output.yaml`` 已被并入 ``configs/llm.yaml`` 的
    ``structured_output:`` 子项；本函数返回该子项 dict（兜底 ``{}``）。

    被 ``llm/structured_output.py`` 调用，控制 JSON 输出修复策略：
    - ``allow_json_repair`` (bool, 默认 True)：是否启用代码栅栏剥离 / 外层
      花括号截取 / 末尾逗号清理；
    - ``repair_strategies`` (list[str])：当前支持
      ``strip_code_fence`` / ``extract_outer_braces`` / ``remove_trailing_commas``；
    - ``fail_on_unparseable`` (bool)：解析失败是否抛错（默认 False，业务层可自行兜底）。
    """
    cfg = load_llm_config()
    block = cfg.get("structured_output") if isinstance(cfg, dict) else None
    return block if isinstance(block, dict) else {}


@lru_cache(maxsize=1)
def load_hypothesis_space_config(path: str = "configs/hypothesis_space.yaml") -> dict[str, Any]:
    """阶段三收敛: 加载假设空间 yaml。

    取代 ``hypothesis_validation/hypothesis_catalog.CATALOG`` 内联 Python 字面量,
    让 ``configs/hypothesis_space.yaml`` 成为单一真相 (single source of truth)。
    专家可改 yaml 即生效,无需修改代码。
    """
    return _load_yaml_dict(path)


@lru_cache(maxsize=1)
def load_evidence_ontology_config(path: str = "configs/evidence_ontology.yaml") -> dict[str, Any]:
    """阶段三收敛: 加载证据本体 yaml。

    取代 ``hypothesis_validation/hypothesis_score_calculator.SUPPORT_MAP`` 内联表,
    让 ``configs/evidence_ontology.yaml`` 成为 evidence -> hypothesis 支持/反驳
    强度的单一真相。
    """
    return _load_yaml_dict(path)


@lru_cache(maxsize=1)
def load_dsp_thresholds_config(path: str = "configs/dsp_thresholds.yaml") -> dict[str, Any]:
    """阶段四 PR 4.3：加载 DSP 阈值与默认值。

    合并自 dsp_defaults / peak_detection / planetary_kinematics /
    theoretical_reference 4 份 yaml，作为 dsp/* 与 skills/* 在 caller 未显式
    给参时的统一默认值来源。

    缺省 / 解析失败 → 空 dict 兜底，业务层用自身硬编码默认值继续运行
    （保持向后兼容，避免 config 文件缺失时崩溃）。
    """
    try:
        return _load_yaml_dict(path)
    except FileNotFoundError:
        return {}


def get_planetary_default_max_harmonic(default: int = 5) -> int:
    """便捷读取行星 GMF 默认谐波数。"""
    cfg = load_dsp_thresholds_config()
    section = cfg.get("planetary_kinematics") if isinstance(cfg, dict) else None
    if isinstance(section, dict) and section.get("default_max_harmonic") is not None:
        try:
            return int(section["default_max_harmonic"])
        except (TypeError, ValueError):
            return default
    return default


def get_peak_detection_default(domain: str | None = None) -> dict[str, Any]:
    """读取 peak_detection.<domain> 子配置。

    ``domain`` 为 ``None`` 或缺失时返回 ``peak_detection.default``。这样调用方
    可以写：``cfg = get_peak_detection_default("fft_spectrum")``，再
    ``cfg.get("min_prominence_pct", 1.0)`` 兜底。
    """
    cfg = load_dsp_thresholds_config()
    block = cfg.get("peak_detection") if isinstance(cfg, dict) else None
    if not isinstance(block, dict):
        return {}
    key = domain or "default"
    section = block.get(key)
    if not isinstance(section, dict):
        section = block.get("default", {})
    return section if isinstance(section, dict) else {}


@lru_cache(maxsize=1)
def load_quality_config(path: str = "configs/quality.yaml") -> dict[str, Any]:
    """阶段四 PR 4.3：加载数据质量阈值 yaml。

    取代 ``dsp/quality.py`` / ``dsp/stationarity.py`` / ``dsp/speed.py`` 中
    分散的硬编码阈值，让 ``configs/quality.yaml`` 成为 sampling / missing /
    saturation / stationarity / speed_variation 的单一真相。

    缺省 / 解析失败 → 空 dict 兜底。
    """
    try:
        return _load_yaml_dict(path)
    except FileNotFoundError:
        return {}


def get_quality_section(name: str) -> dict[str, Any]:
    """读取 quality.<name> 子配置（如 ``sampling`` / ``missing_value`` / ``saturation`` /
    ``stationarity`` / ``speed_variation`` / ``segment``）。缺失返回空 dict。
    """
    cfg = load_quality_config()
    block = cfg.get("quality") if isinstance(cfg, dict) else None
    if not isinstance(block, dict):
        return {}
    section = block.get(name)
    return section if isinstance(section, dict) else {}
