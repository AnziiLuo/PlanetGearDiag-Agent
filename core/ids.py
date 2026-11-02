"""统一 ID 生成器。

设计原则
--------
* 所有业务 ID 必须从这里申请，**不要**直接暴露数据库自增主键作为对外 ID；
* ID 形如 ``ASSET_20260424102030_a1b2c3d4`` —— 前缀人类可读、时间戳便于排序、
  尾部 8 位随机十六进制保证唯一性；
* 前缀字符串集中在 ``configs/system.yaml`` 的 ``ids:`` 段，``IdPrefixConfig``
  pydantic 模型校验默认值，避免漂移；
* 阶段 1 仅使用 asset / signal / session / tool_call / evidence / artifact 等
  少数前缀，但所有阶段（含 stage 8）的前缀都集中在本文件，方便审计。

新增前缀步骤
------------
1. 在 ``configs/system.yaml`` 的 ``ids:`` 段加上 ``xxx_prefix: XXX``；
2. 在 ``core/config.IdPrefixConfig`` 上加同名字段并给出默认值，避免老配置缺失就崩；
3. 在本文件加 ``new_xxx_id()``。
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from core.config import load_yaml_config


def _generate(prefix: str) -> str:
    """构造 ``<PREFIX>_<UTC时间戳>_<8位hex>`` 形式的 ID。

    时间戳使用 UTC 是为了让多时区的部署对齐，便于日志聚合时排序。
    """
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    suffix = uuid4().hex[:8]
    return f"{prefix}_{ts}_{suffix}"


def new_asset_id() -> str:
    return _generate(load_yaml_config().ids.asset_prefix)


def new_signal_id() -> str:
    return _generate(load_yaml_config().ids.signal_prefix)


def new_session_id() -> str:
    return _generate(load_yaml_config().ids.session_prefix)


def new_tool_call_id() -> str:
    return _generate(load_yaml_config().ids.tool_call_prefix)


def new_evidence_id() -> str:
    return _generate(load_yaml_config().ids.evidence_prefix)


def new_reference_id() -> str:
    return _generate(load_yaml_config().ids.reference_prefix)


def new_quality_report_id() -> str:
    return _generate(load_yaml_config().ids.quality_report_prefix)


def new_segment_id() -> str:
    return _generate(load_yaml_config().ids.segment_prefix)


def new_tachometer_id() -> str:
    return _generate(load_yaml_config().ids.tachometer_prefix)


def new_analysis_result_id() -> str:
    return _generate(load_yaml_config().ids.analysis_result_prefix)


def new_peak_table_id() -> str:
    return _generate(load_yaml_config().ids.peak_table_prefix)


def new_artifact_id() -> str:
    return _generate(load_yaml_config().ids.artifact_prefix)


def new_hypothesis_id() -> str:
    return _generate(load_yaml_config().ids.hypothesis_prefix)


def new_edge_id() -> str:
    return _generate(load_yaml_config().ids.edge_prefix)


def new_contradiction_id() -> str:
    return _generate(load_yaml_config().ids.contradiction_prefix)


def new_agent_run_id() -> str:
    return _generate(load_yaml_config().ids.agent_run_prefix)


def new_agent_step_id() -> str:
    return _generate(load_yaml_config().ids.agent_step_prefix)


def new_agent_message_id() -> str:
    return _generate(load_yaml_config().ids.agent_message_prefix)


def new_tool_decision_id() -> str:
    return _generate(load_yaml_config().ids.tool_decision_prefix)


def new_parameter_plan_id() -> str:
    return _generate(load_yaml_config().ids.parameter_plan_prefix)


def new_validation_record_id() -> str:
    return _generate(load_yaml_config().ids.validation_record_prefix)


def new_human_gate_id() -> str:
    return _generate(load_yaml_config().ids.human_gate_prefix)


def new_document_id() -> str:
    return _generate(load_yaml_config().ids.document_prefix)


def new_chunk_id() -> str:
    return _generate(load_yaml_config().ids.chunk_prefix)


def new_knowledge_card_id() -> str:
    return _generate(load_yaml_config().ids.knowledge_card_prefix)


def new_embedding_id() -> str:
    return _generate(load_yaml_config().ids.embedding_prefix)


def new_retrieval_query_id() -> str:
    return _generate(load_yaml_config().ids.retrieval_query_prefix)


def new_retrieval_result_id() -> str:
    return _generate(load_yaml_config().ids.retrieval_result_prefix)


def new_rag_claim_id() -> str:
    return _generate(load_yaml_config().ids.rag_claim_prefix)


def new_citation_id() -> str:
    return _generate(load_yaml_config().ids.citation_prefix)


def new_claim_verification_id() -> str:
    return _generate(load_yaml_config().ids.claim_verification_prefix)


def new_rag_step_id() -> str:
    return _generate(load_yaml_config().ids.rag_step_prefix)


def new_report_id() -> str:
    return _generate(load_yaml_config().ids.report_prefix)


def new_report_section_id() -> str:
    return _generate(load_yaml_config().ids.report_section_prefix)


def new_report_claim_id() -> str:
    return _generate(load_yaml_config().ids.report_claim_prefix)


def new_report_validation_id() -> str:
    return _generate(load_yaml_config().ids.report_validation_prefix)


def new_report_validation_issue_id() -> str:
    return _generate(load_yaml_config().ids.report_validation_issue_prefix)


def new_report_export_id() -> str:
    return _generate(load_yaml_config().ids.report_export_prefix)


def new_review_id() -> str:
    return _generate(load_yaml_config().ids.review_prefix)


def new_review_comment_id() -> str:
    return _generate(load_yaml_config().ids.review_comment_prefix)


def new_report_audit_id() -> str:
    return _generate(load_yaml_config().ids.report_audit_prefix)


def new_benchmark_dataset_id() -> str:
    return _generate(load_yaml_config().ids.benchmark_dataset_prefix)


def new_benchmark_task_id() -> str:
    return _generate(load_yaml_config().ids.benchmark_task_prefix)


def new_expert_trajectory_id() -> str:
    return _generate(load_yaml_config().ids.expert_trajectory_prefix)


def new_evaluation_run_id() -> str:
    return _generate(load_yaml_config().ids.evaluation_run_prefix)


def new_task_metric_result_id() -> str:
    return _generate(load_yaml_config().ids.task_metric_result_prefix)


def new_aggregate_metric_result_id() -> str:
    return _generate(load_yaml_config().ids.aggregate_metric_result_prefix)


def new_baseline_result_id() -> str:
    return _generate(load_yaml_config().ids.baseline_result_prefix)


def new_ablation_result_id() -> str:
    return _generate(load_yaml_config().ids.ablation_result_prefix)


def new_error_case_id() -> str:
    return _generate(load_yaml_config().ids.error_case_prefix)


def new_expert_annotation_id() -> str:
    return _generate(load_yaml_config().ids.expert_annotation_prefix)


def new_leaderboard_entry_id() -> str:
    return _generate(load_yaml_config().ids.leaderboard_entry_prefix)


# ----------------------------------------------------------------------
# 阶段六 b: NotebookLM 后端的 ID 生成器
# 不走 system.yaml,因为这些 ID 在 NotebookLM 后端启用前不会出现,加配置反而拖累
# 老配置兼容性。前缀按照阶段六命名风格手写。
# ----------------------------------------------------------------------

def new_notebooklm_chat_id() -> str:
    return _generate("NLMCHAT")
