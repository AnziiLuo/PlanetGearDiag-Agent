"""阶段 3 PR 3.9 + 阶段 6 PR 6.3 收尾：跨 schema 字段对齐契约测试。

为什么需要
----------
``重构实施方案.md`` §4.2 验收标准列了 6 条 grep / pytest 检查（第二条
``tests/contract/test_schema_alignment.py``）。本测试做的是"把字段对齐
约束变成可执行的 CI gate"——任何把字段拆双份、把枚举又分散到 schema
内联 ``Literal``、删除 ``schemas/_enums.py`` 共享枚举的 PR 立刻被抓住。

测试做什么
----------
1. ``test_evidence_graph_edge_single_source``：``EvidenceGraphEdge`` 必须
   只在 ``schemas/evidence_graph_schema.py`` 一处出现（阶段 3 PR 3.1 的
   单源约束）。``db/models.py`` 中的 ``EvidenceGraphEdgeModel`` 是 ORM 类
   命名约定（``Model`` 后缀），不算双源。
2. ``test_envelope_recommended_band_uses_low_high_hz``：envelope skill /
   ReportValidator / EnvelopeAnalysisResult 都用 ``low_hz/high_hz``，没人
   再写 ``band_low/band_high`` 字段名（PR 1.2 + PR 3.8）。
3. ``test_shared_enums_module_exports_minimum_set``：``schemas/_enums.py``
   必须暴露 PR 3.9 列出的最小枚举集（``RunStatus`` / ``HypothesisConfidenceLevel`` /
   ``CritiqueSeverity`` / ``RAGPurpose`` / ``ReportStatus`` / ``SessionStatus``）。
4. ``test_core_typing_module_exports_minimum_set``：``core/typing.py`` 暴露
   PR 3.9 列出的小型 TypeAlias。
5. ``test_required_parameter_accuracy_field_consistent``：``regression_gates.yaml`` /
   ``metrics.yaml`` 用 ``required_parameter_accuracy``，不再以单独 ``parameter_accuracy``
   字段名出现（PR 1.3 + PR 3.8）。

为什么放在 contract/ 而不是 unit/
----------------------------------
跨多个模块的字段对齐属于"系统级契约"，与 ``test_alembic_sync.py``（schema
迁移一致性）属同一类——分类放 contract/，让 CI 能跟 alembic 契约一起
作为"上线 gate"被独立调度。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _read_python_files(rel_dir: str) -> dict[Path, str]:
    """读 ``rel_dir`` 下所有 .py（忽略 __pycache__）—— 用于多次 grep 复用。"""
    base = REPO_ROOT / rel_dir
    out: dict[Path, str] = {}
    for path in base.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        try:
            out[path] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
    return out


def test_evidence_graph_edge_single_source() -> None:
    """``class EvidenceGraphEdge(BaseModel|...)`` 必须只在
    ``schemas/evidence_graph_schema.py`` 出现。

    阶段 3 PR 3.1：``EvidenceGraphEdge`` 同名两类（``hypothesis_schema`` 扁
    平版 vs ``evidence_graph_schema`` 通用版）已收敛到 evidence_graph_schema。
    本测试用 ``\\bEvidenceGraphEdge\\b\\(`` 做正则确保不会误抓
    ``EvidenceGraphEdgeModel``（ORM 类后缀）。
    """
    pattern = re.compile(r"^\s*class\s+EvidenceGraphEdge\s*\(", re.MULTILINE)
    hits: list[tuple[Path, int]] = []
    for path, content in _read_python_files("schemas").items():
        for m in pattern.finditer(content):
            hits.append((path, content[: m.start()].count("\n") + 1))

    assert hits, "schemas/ 下找不到 EvidenceGraphEdge 类定义"

    canonical = REPO_ROOT / "schemas" / "evidence_graph_schema.py"
    extras = [(p, ln) for p, ln in hits if p != canonical]
    assert not extras, (
        "EvidenceGraphEdge 双源未消除（阶段 3 PR 3.1）：除 "
        "schemas/evidence_graph_schema.py 外不应再有定义。\n"
        + "\n".join(f"  - {p.relative_to(REPO_ROOT)}:{ln}" for p, ln in extras)
    )


def test_envelope_recommended_band_uses_low_high_hz() -> None:
    """envelope skill / report validator 应统一用 ``low_hz/high_hz`` 字段名。

    阶段 1 PR 1.2 + 阶段 3 PR 3.8：``band_low/band_high`` 已在 report/ +
    skills/(除 fast_kurtogram 内部 ``best_band_low_hz``) + schemas/ 全部
    消除。本测试只针对**字段名**（不是子串）。
    """
    # 把"业务字段"和"算法内部字段"区分开。允许 ``best_band_low_hz`` /
    # ``best_band_high_hz`` 因为它们是 fast_kurtogram 算法内部约定。
    field_pattern = re.compile(
        r'(?<![\w_])(?:"|\')band_(?:low|high)(?:"|\')|(?<![\w_])band_(?:low|high)\b'
    )

    targets = ["report", "schemas"]  # skills 目录里 fast_kurtogram 用 best_band_*
    hits: list[tuple[Path, int, str]] = []
    for target in targets:
        for path, content in _read_python_files(target).items():
            for m in field_pattern.finditer(content):
                line = content[: m.start()].count("\n") + 1
                snippet = content.splitlines()[line - 1].strip()
                # 排除字符串里以 ``best_band_low_hz`` / ``best_band_high_hz``
                # 形式出现的算法内部字段
                if "best_band_low" in snippet or "best_band_high" in snippet:
                    continue
                hits.append((path, line, snippet))

    assert not hits, (
        "report/ + schemas/ 里仍有 band_low/band_high 字段（PR 1.2 + 3.8 应"
        "全局换为 low_hz/high_hz）：\n"
        + "\n".join(
            f"  - {p.relative_to(REPO_ROOT)}:{ln}: {snip}" for p, ln, snip in hits
        )
    )


def test_shared_enums_module_exports_minimum_set() -> None:
    """``schemas/_enums.py`` 必须暴露 PR 3.9 列出的最小枚举集。"""
    from schemas import _enums

    required = {
        "RunStatus",
        "HypothesisConfidenceLevel",
        "CritiqueSeverity",
        "RAGPurpose",
        "ReportStatus",
        "SessionStatus",
        "ReportLanguage",
        "ReportType",
    }
    exposed = set(getattr(_enums, "__all__", []))
    missing = required - exposed
    assert not missing, (
        f"schemas/_enums.py 缺少必备枚举（PR 3.9 收敛清单）：{sorted(missing)}"
    )


def test_core_typing_module_exports_minimum_set() -> None:
    """``core/typing.py`` 必须暴露 PR 3.9 列出的小型 TypeAlias。"""
    from core import typing as core_typing

    required = {"SpectrumAxisKind", "DataQualityLevel", "ReferenceReliability"}
    exposed = set(getattr(core_typing, "__all__", []))
    missing = required - exposed
    assert not missing, (
        f"core/typing.py 缺少必备 TypeAlias（PR 3.9 收敛清单）：{sorted(missing)}"
    )


def test_required_parameter_accuracy_field_consistent() -> None:
    """``configs/regression_gates.yaml`` / ``configs/metrics.yaml`` 用
    ``required_parameter_accuracy``，不应以**单独的 ``parameter_accuracy`` 字段**
    形式出现（阶段 1 PR 1.3 + 阶段 3 PR 3.8）。

    判定方式：在每行的 yaml ``key:`` 位置检测，避免把
    ``required_parameter_accuracy:`` 误当成 ``parameter_accuracy:``（后缀匹配）。
    """
    pattern_strict_key = re.compile(r"^\s*parameter_accuracy\s*:")
    bad: list[tuple[Path, int, str]] = []
    for yaml_name in ("regression_gates.yaml", "metrics.yaml"):
        yaml_path = REPO_ROOT / "configs" / yaml_name
        if not yaml_path.exists():
            continue
        for idx, line in enumerate(yaml_path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern_strict_key.match(line):
                bad.append((yaml_path, idx, line.strip()))

    assert not bad, (
        "configs/regression_gates.yaml 或 metrics.yaml 仍有单独 "
        "``parameter_accuracy:`` 键（应用 ``required_parameter_accuracy:``）：\n"
        + "\n".join(
            f"  - {p.relative_to(REPO_ROOT)}:{ln}: {snip}" for p, ln, snip in bad
        )
    )


def test_hypothesis_confidence_three_levels_only() -> None:
    """``HypothesisConfidenceLevel`` 收敛到 3 档（low/medium/high）。

    阶段 3 PR 3.4：``confidence_level: Literal[6 档]`` 已收敛到 3 档。
    本测试断言 ``schemas/_enums.HypothesisConfidenceLevel`` 的 ``__args__``
    精确等于 {high, medium, low}。
    """
    from schemas._enums import HypothesisConfidenceLevel

    args = set(getattr(HypothesisConfidenceLevel, "__args__", ()))
    assert args == {"high", "medium", "low"}, (
        f"HypothesisConfidenceLevel 应只有 3 档 (high/medium/low)，实际：{sorted(args)}"
    )
