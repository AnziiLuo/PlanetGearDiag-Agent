"""I2 (PoC改进建议): docs/skills.md 文档中的 skill 名必须存在于注册表。

背景: docs/skills.md 曾列出不存在的 `sideband_symmetry_analyzer`, 直接模式按文档调用
即报 "skill not found"。本测试防文档与注册表再次漂移 (方向: 文档 ⊆ 注册表)。
"""
from __future__ import annotations

import re
from pathlib import Path

from app.dependencies import get_skill_registry

_ROOT = Path(__file__).resolve().parents[2]
# 匹配 skill 速查节的 bullet 格式: "- `name` — 描述"
_BULLET = re.compile(r"^- `([a-z][a-z0-9_]+)` [—-]", re.MULTILINE)


def test_documented_skill_bullets_exist_in_registry():
    text = (_ROOT / "docs/skills.md").read_text(encoding="utf-8")
    documented = set(_BULLET.findall(text))
    assert documented, "docs/skills.md skill 速查节解析为空 — bullet 格式可能变了, 请更新正则"
    registered = {card["name"] for card in get_skill_registry().list_action_cards()}
    # deterministic 前置不在 LLM 注册表但在文档中说明, 白名单放行
    deterministic_pre = {"metadata_validator", "unit_converter", "operating_condition_parser", "baseline_impulsiveness_check"}
    missing = documented - registered - deterministic_pre
    assert not missing, f"docs/skills.md 提及但注册表不存在的 skill: {sorted(missing)}"
