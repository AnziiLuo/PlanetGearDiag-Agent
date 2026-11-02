"""修法六.2 分域启发式 `_targets_diagnosis` 的回归测试。

2026-07-13 误伤实证: RAG knowledge_claim 的机理陈述
"局部故障必然会在包络谱中激发出故障特征频率 f_pf" 被升级为 blocking ——
"必然"后 24 字符窗内的"故障特征频率"(术语) 触发了 _FAULT_WORDS。
修复: 机理谓词放行 (必然会/将/伴随/产生…) + 术语中性化 (故障特征频率等)。
判定式表述 ("必然是行星轮故障" / "本次…必然") 必须仍被拦截。
"""
from __future__ import annotations

import pytest

from report.faithfulness_checker import _targets_diagnosis


@pytest.mark.parametrize(
    "text",
    [
        # 2026-07-13 真实误伤两例 (REPORT_20260713032704, knowledge_claim)
        "且局部故障必然会在包络谱中激发出故障特征频率 $f_{pf}$ 及其倍频",
        "原始峭度接近 3 表明信号具有稳态特征，而局部故障必然伴随信号统计特性的非平稳突变",
        # 2026-07-11 案例 (固定覆盖链问题分析 §11.3.7): 教科书物理转述
        "时变传递路径必然产生 fc 边带",
        # 其他机理谓词形态
        "偏心必然导致啮合中心距周期变化",
        "该机制必然在频谱中表现为对称边带",
    ],
)
def test_mechanism_statements_do_not_target_diagnosis(text: str):
    assert _targets_diagnosis(text, ["必然"]) is False


@pytest.mark.parametrize(
    "text",
    [
        "因此本设备必然是行星轮局部故障",
        "结论: 必然为太阳轮裂纹",
        "本次诊断中该现象必然出现",
        "综合判定为必然存在齿面剥落",
    ],
)
def test_verdict_statements_target_diagnosis(text: str):
    assert _targets_diagnosis(text, ["必然"]) is True
