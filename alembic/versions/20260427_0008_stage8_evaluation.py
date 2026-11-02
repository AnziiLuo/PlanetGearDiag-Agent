"""stage8 evaluation tables (benchmarks / runs / metrics / baselines / ablations / errors / annotations / leaderboard)

Revision ID: 20260427_0008
Revises: 20260426_0007
Create Date: 2026-04-27

阶段 6 PR 6.2：补阶段 8 GearBench 评测体系的 11 张表迁移。
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260427_0008"
down_revision = "20260426_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "benchmark_datasets",
        sa.Column("dataset_id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("task_ids", sa.JSON(), nullable=False),
        sa.Column("splits", sa.JSON(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "benchmark_tasks",
        sa.Column("task_id", sa.String(length=64), primary_key=True),
        sa.Column("dataset_id", sa.String(length=64), sa.ForeignKey("benchmark_datasets.dataset_id"), nullable=False),
        sa.Column("task_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("difficulty", sa.String(length=16), nullable=False),
        sa.Column("task_json", sa.JSON(), nullable=False),
        sa.Column("ground_truth_json", sa.JSON(), nullable=False),
        sa.Column("expert_trajectory_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_benchmark_tasks_dataset_id", "benchmark_tasks", ["dataset_id"])
    op.create_index("ix_benchmark_tasks_task_type", "benchmark_tasks", ["task_type"])
    op.create_index("ix_benchmark_tasks_expert_trajectory_id", "benchmark_tasks", ["expert_trajectory_id"])

    op.create_table(
        "expert_trajectories",
        sa.Column("expert_trajectory_id", sa.String(length=64), primary_key=True),
        sa.Column("task_id", sa.String(length=64), sa.ForeignKey("benchmark_tasks.task_id"), nullable=False),
        sa.Column("trajectory_json", sa.JSON(), nullable=False),
        sa.Column("expert_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_expert_trajectories_task_id", "expert_trajectories", ["task_id"])

    op.create_table(
        "evaluation_runs",
        sa.Column("eval_run_id", sa.String(length=64), primary_key=True),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("total_tasks", sa.Integer(), nullable=False),
        sa.Column("completed_tasks", sa.Integer(), nullable=False),
        sa.Column("failed_tasks", sa.Integer(), nullable=False),
        sa.Column("aggregate_metric_result_id", sa.String(length=64), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_evaluation_runs_status", "evaluation_runs", ["status"])

    op.create_table(
        "task_metric_results",
        sa.Column("task_metric_result_id", sa.String(length=64), primary_key=True),
        sa.Column("eval_run_id", sa.String(length=64), sa.ForeignKey("evaluation_runs.eval_run_id"), nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("agent_run_id", sa.String(length=64), nullable=True),
        sa.Column("report_id", sa.String(length=64), nullable=True),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("error_tags_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_task_metric_results_eval_run_id", "task_metric_results", ["eval_run_id"])
    op.create_index("ix_task_metric_results_task_id", "task_metric_results", ["task_id"])
    op.create_index("ix_task_metric_results_agent_run_id", "task_metric_results", ["agent_run_id"])
    op.create_index("ix_task_metric_results_report_id", "task_metric_results", ["report_id"])

    op.create_table(
        "aggregate_metric_results",
        sa.Column("aggregate_metric_result_id", sa.String(length=64), primary_key=True),
        sa.Column("eval_run_id", sa.String(length=64), sa.ForeignKey("evaluation_runs.eval_run_id"), nullable=False),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("by_task_type_json", sa.JSON(), nullable=False),
        sa.Column("by_fault_type_json", sa.JSON(), nullable=False),
        sa.Column("by_difficulty_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_aggregate_metric_results_eval_run_id", "aggregate_metric_results", ["eval_run_id"])

    op.create_table(
        "baseline_results",
        sa.Column("baseline_result_id", sa.String(length=64), primary_key=True),
        sa.Column("eval_run_id", sa.String(length=64), sa.ForeignKey("evaluation_runs.eval_run_id"), nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("baseline_name", sa.String(length=64), nullable=False),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("output_summary", sa.JSON(), nullable=False),
        sa.Column("error_tags_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_baseline_results_eval_run_id", "baseline_results", ["eval_run_id"])
    op.create_index("ix_baseline_results_task_id", "baseline_results", ["task_id"])
    op.create_index("ix_baseline_results_baseline_name", "baseline_results", ["baseline_name"])

    op.create_table(
        "ablation_results",
        sa.Column("ablation_result_id", sa.String(length=64), primary_key=True),
        sa.Column("eval_run_id", sa.String(length=64), sa.ForeignKey("evaluation_runs.eval_run_id"), nullable=False),
        sa.Column("experiment_name", sa.String(length=128), nullable=False),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ablation_results_eval_run_id", "ablation_results", ["eval_run_id"])
    op.create_index("ix_ablation_results_experiment_name", "ablation_results", ["experiment_name"])

    op.create_table(
        "error_cases",
        sa.Column("error_case_id", sa.String(length=64), primary_key=True),
        sa.Column("eval_run_id", sa.String(length=64), sa.ForeignKey("evaluation_runs.eval_run_id"), nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("root_cause", sa.Text(), nullable=True),
        sa.Column("related_agent_step_ids", sa.JSON(), nullable=False),
        sa.Column("related_tool_call_ids", sa.JSON(), nullable=False),
        sa.Column("related_evidence_ids", sa.JSON(), nullable=False),
        sa.Column("related_report_claim_ids", sa.JSON(), nullable=False),
        sa.Column("suggested_fix", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_error_cases_eval_run_id", "error_cases", ["eval_run_id"])
    op.create_index("ix_error_cases_task_id", "error_cases", ["task_id"])
    op.create_index("ix_error_cases_category", "error_cases", ["category"])

    op.create_table(
        "expert_annotations",
        sa.Column("annotation_id", sa.String(length=64), primary_key=True),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("annotator_id", sa.String(length=128), nullable=False),
        sa.Column("ground_truth_fault_state", sa.String(length=32), nullable=False),
        sa.Column("ground_truth_fault_component", sa.String(length=64), nullable=True),
        sa.Column("ground_truth_fault_type", sa.String(length=64), nullable=True),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("verified_by", sa.String(length=32), nullable=False),
        sa.Column("expected_evidence_types", sa.JSON(), nullable=False),
        sa.Column("forbidden_overclaims", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_expert_annotations_task_id", "expert_annotations", ["task_id"])

    op.create_table(
        "leaderboard_entries",
        sa.Column("leaderboard_entry_id", sa.String(length=64), primary_key=True),
        sa.Column("leaderboard_id", sa.String(length=64), nullable=False),
        sa.Column("system_config_name", sa.String(length=128), nullable=False),
        sa.Column("llm_provider", sa.String(length=64), nullable=True),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column("eval_run_id", sa.String(length=64), nullable=False),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("rank_metric_name", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_leaderboard_entries_leaderboard_id", "leaderboard_entries", ["leaderboard_id"])
    op.create_index("ix_leaderboard_entries_eval_run_id", "leaderboard_entries", ["eval_run_id"])


def downgrade() -> None:
    op.drop_index("ix_leaderboard_entries_eval_run_id", table_name="leaderboard_entries")
    op.drop_index("ix_leaderboard_entries_leaderboard_id", table_name="leaderboard_entries")
    op.drop_table("leaderboard_entries")

    op.drop_index("ix_expert_annotations_task_id", table_name="expert_annotations")
    op.drop_table("expert_annotations")

    op.drop_index("ix_error_cases_category", table_name="error_cases")
    op.drop_index("ix_error_cases_task_id", table_name="error_cases")
    op.drop_index("ix_error_cases_eval_run_id", table_name="error_cases")
    op.drop_table("error_cases")

    op.drop_index("ix_ablation_results_experiment_name", table_name="ablation_results")
    op.drop_index("ix_ablation_results_eval_run_id", table_name="ablation_results")
    op.drop_table("ablation_results")

    op.drop_index("ix_baseline_results_baseline_name", table_name="baseline_results")
    op.drop_index("ix_baseline_results_task_id", table_name="baseline_results")
    op.drop_index("ix_baseline_results_eval_run_id", table_name="baseline_results")
    op.drop_table("baseline_results")

    op.drop_index("ix_aggregate_metric_results_eval_run_id", table_name="aggregate_metric_results")
    op.drop_table("aggregate_metric_results")

    op.drop_index("ix_task_metric_results_report_id", table_name="task_metric_results")
    op.drop_index("ix_task_metric_results_agent_run_id", table_name="task_metric_results")
    op.drop_index("ix_task_metric_results_task_id", table_name="task_metric_results")
    op.drop_index("ix_task_metric_results_eval_run_id", table_name="task_metric_results")
    op.drop_table("task_metric_results")

    op.drop_index("ix_evaluation_runs_status", table_name="evaluation_runs")
    op.drop_table("evaluation_runs")

    op.drop_index("ix_expert_trajectories_task_id", table_name="expert_trajectories")
    op.drop_table("expert_trajectories")

    op.drop_index("ix_benchmark_tasks_expert_trajectory_id", table_name="benchmark_tasks")
    op.drop_index("ix_benchmark_tasks_task_type", table_name="benchmark_tasks")
    op.drop_index("ix_benchmark_tasks_dataset_id", table_name="benchmark_tasks")
    op.drop_table("benchmark_tasks")

    op.drop_table("benchmark_datasets")
