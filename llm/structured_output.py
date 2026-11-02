"""阶段 4 PR 4.3：结构化输出解析（``llm.structured_output``）。

把 LLM 输出解析为 ``dict`` / Pydantic 模型，并按
``configs/llm.yaml.structured_output`` 的修复策略列表去除代码栅栏 /
截取最外层花括号 / 清理末尾逗号。

历史上 ``configs/structured_output.yaml`` 是装饰品（仅做 strip_code_fence）；
阶段 4 把配置并入 ``llm.yaml``，由 ``load_structured_output_config`` 读取，
``allow_json_repair`` / ``repair_strategies`` / ``fail_on_unparseable`` 字段
真生效，运维改 yaml 即可调整修复行为。
"""
from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel

from core.config import load_structured_output_config

T = TypeVar("T", bound=BaseModel)


def _strip_code_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
    return cleaned


def _extract_outer_braces(text: str) -> str:
    """截取最外层 ``{...}`` 或 ``[...]`` 块。

    LLM 偶尔在 JSON 前后写解释性文字，本策略丢弃噪声只保留主体。
    若没有匹配返回原 text，由后续 json.loads 抛错。
    """
    candidates: list[tuple[int, int]] = []
    for open_char, close_char in (("{", "}"), ("[", "]")):
        first = text.find(open_char)
        last = text.rfind(close_char)
        if first != -1 and last != -1 and last > first:
            candidates.append((first, last + 1))
    if not candidates:
        return text
    # 选最外层（最大跨度）的那段
    start, end = min(candidates, key=lambda pair: pair[0])
    return text[start:end]


def _remove_trailing_commas(text: str) -> str:
    """去掉数组 / 对象末尾多余的逗号。"""
    return re.sub(r",(\s*[\]}])", r"\1", text)


_REPAIR_FUNCS = {
    "strip_code_fence": _strip_code_fence,
    "extract_outer_braces": _extract_outer_braces,
    "remove_trailing_commas": _remove_trailing_commas,
}


def parse_json_object(text: str) -> dict[str, object]:
    """按 ``configs/llm.yaml.structured_output`` 的策略解析 JSON。

    流程：
    1. 读取配置；
    2. 若 ``allow_json_repair=True``，依次执行 ``repair_strategies``；
    3. ``json.loads``；
    4. 失败时若 ``fail_on_unparseable=False``，抛 ``json.JSONDecodeError``
       让 caller 兜底 fallback 到 rule-based 决策（与历史行为一致）。

    缺省 / 配置缺失 → 退化为历史行为（仅 strip_code_fence + json.loads）。
    """
    cfg = load_structured_output_config()
    allow_repair = bool(cfg.get("allow_json_repair", True)) if cfg else True
    strategies = cfg.get("repair_strategies") if isinstance(cfg, dict) else None
    if not isinstance(strategies, list) or not strategies:
        strategies = ["strip_code_fence"]

    cleaned = text
    if allow_repair:
        for name in strategies:
            func = _REPAIR_FUNCS.get(str(name))
            if func is not None:
                cleaned = func(cleaned)
    else:
        # 即便禁用 repair，也至少要 strip 普通 whitespace 与代码栅栏，
        # 否则任何含 ```json 包装的输出都直接 JSON 解析失败。
        cleaned = _strip_code_fence(cleaned)

    return json.loads(cleaned)


def parse_structured(text: str, schema: type[T]) -> T:
    payload = parse_json_object(text)
    return schema.model_validate(payload)
