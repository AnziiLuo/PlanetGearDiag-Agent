"""K1(b) (PoC改进建议): 回归资产失效协议 —— 裁定基准标注 + 真值到达自动待审。

背景 (⑦→⑥→代码 的错误固化链): 无 ground truth 时写下的"谁对"裁定 (6/23 sun 最可信)
经收敛目标、回归用例 5.2、`_MEMBER_REF_MAP` 白名单固化进代码, 真值 (600rpm=行星轮裂纹)
到达后反转, 但断言资产没有自动进入复审队列。

协议:
- 凡编码了数据集"谁对"裁定的回归测试, 文件 docstring 必须标注
  ``adjudication_basis: ground_truth`` / ``no_ground_truth`` / ``mechanism_only``;
- ``no_ground_truth`` 的文件一旦其引用的数据集在 GROUND_TRUTHS 注册表中出现真值,
  本测试 fail 并提示复审 (断言从"固定部件排序"改写为"给定证据形态下的正确路由")。
"""
from __future__ import annotations

import re
from pathlib import Path

# 真值注册表: 数据集 token → (真值结论, 依据)。新真值到达时在此登记。
GROUND_TRUTHS: dict[str, tuple[str, str]] = {
    "data600rpm": ("planet_gear_local_fault", "600rpm 基准数据实际故障为行星轮裂纹 (方案对比.md ground truth)"),
}

_TESTS_DIR = Path(__file__).resolve().parent.parent
_MARKER_RE = re.compile(r"adjudication_basis:\s*(ground_truth|no_ground_truth|mechanism_only)")
# 编码"固定部件排序"裁定的启发式 (sun > planet / planet < sun 类断言)。
_VERDICT_ASSERT_RE = re.compile(
    r"assert[^\n]*(sun_gear_local_fault[^\n]*[><][^\n]*planet_gear_local_fault"
    r"|planet_gear_local_fault[^\n]*[><][^\n]*sun_gear_local_fault)"
)


def _iter_regression_files() -> list[Path]:
    return sorted(p for p in _TESTS_DIR.rglob("test_*.py") if p.name != Path(__file__).name)


def test_no_ground_truth_assertions_reviewed_when_truth_arrives():
    """no_ground_truth 标注的文件引用了已有真值的数据集 → 进入待审 (fail 提示复审)。"""
    stale: list[str] = []
    for path in _iter_regression_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        m = _MARKER_RE.search(text)
        if not m or m.group(1) != "no_ground_truth":
            continue
        for dataset, (verdict, basis) in GROUND_TRUTHS.items():
            if dataset in text:
                stale.append(
                    f"{path.name}: 标注 no_ground_truth 但引用的数据集 {dataset} 已有真值 "
                    f"({verdict}; {basis}) —— 请复审其断言并改标 ground_truth"
                )
    assert not stale, "K1b 回归资产待审:\n" + "\n".join(stale)


def test_member_ordering_verdicts_carry_adjudication_marker():
    """编码 sun/planet 固定排序裁定的断言必须带 adjudication_basis 标注 (防裁定固化无痕)。"""
    unmarked: list[str] = []
    for path in _iter_regression_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        if _VERDICT_ASSERT_RE.search(text) and not _MARKER_RE.search(text):
            unmarked.append(path.name)
    assert not unmarked, (
        "以下文件编码了 sun/planet 排序裁定但缺 adjudication_basis 标注 (K1b 协议): "
        + ", ".join(unmarked)
    )
