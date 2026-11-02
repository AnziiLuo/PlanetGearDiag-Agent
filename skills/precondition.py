"""Skill 前置条件检查的统一容器与构造助手。

契约：每个 ``BaseSkill`` 在 ``run`` 之前先调用 ``check_preconditions``，
后者必须返回一个布尔的 *是否通过* + 警告列表。这个返回值不仅会写入
``ToolCallRecord.precondition_result_json`` 用于审计，还会决定执行器是否应
*跳过* 而非 *失败*：

* 通过 → 继续执行 ``run``；
* 不通过 → 整个调用以 ``status=skipped`` 结束，但仍生成 ToolCallRecord（避免静默
  失败导致后续 evaluator 找不到记录）。

为了让所有 skill 用同一种结构，把 dict-based 返回收敛到一个 dataclass，
并提供 ``passed_result`` / ``failed_result`` 两个工厂函数。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PreconditionResult:
    """Skill 前置检查结果。

    ``passed=False`` 时，``warnings`` 列表必须至少有一项可读说明，否则上层
    很难分类错误。``details`` 用于结构化诊断信息（例如缺哪几个字段）。
    """

    passed: bool
    warnings: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "warnings": list(self.warnings),
            "details": dict(self.details),
        }


def passed_result(details: dict[str, Any] | None = None) -> PreconditionResult:
    """前置条件全部通过时使用。"""
    return PreconditionResult(passed=True, warnings=[], details=details or {})


def failed_result(reason: str, *, details: dict[str, Any] | None = None) -> PreconditionResult:
    """前置条件未通过；reason 会同时写入 warnings 列表。"""
    return PreconditionResult(passed=False, warnings=[reason], details=details or {})


def require_keys(parameters: dict[str, Any], keys: list[str]) -> PreconditionResult:
    """通用助手：检查 ``parameters`` 是否包含全部必填键。

    用法（在某个 skill 的 ``check_preconditions`` 里）::

        result = require_keys(parameters, ["signal_id"])
        if not result.passed:
            return result.to_dict()
    """
    missing = [k for k in keys if k not in parameters]
    if missing:
        return failed_result(
            f"missing required parameters: {', '.join(missing)}",
            details={"missing_keys": missing},
        )
    return passed_result()
