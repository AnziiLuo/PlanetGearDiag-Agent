"""替代原因生成器。

为某个故障假设给出"看起来一样但实际不是同一原因"的替代解释列表。
目的是防止确认性偏差,要求:即使 top-1 假设分数很高,系统也必须暴露
至少 1-2 个 confusing factor。

输入:
- ``hypothesis_name``: 当前 top-1 假设的 name
- ``evidences``     : 当前会话已有的全部 evidence

输出:
- 去重后的替代解释列表(<=4 条),每条都是 catalog 里的 hypothesis name。
"""
from __future__ import annotations

from schemas.evidence_schema import EvidenceObject


def generate_alternatives(hypothesis_name: str, evidences: list[EvidenceObject]) -> list[str]:
    """根据 evidence 类型与目标假设的 confusing factor 生成替代解释。"""
    alternatives: list[str] = []
    evidence_types = {item.evidence_type for item in evidences}

    # 仅有冲击带候选但缺少理论匹配 ⇒ 提醒可能是结构共振
    if "impulsive_frequency_band_candidate" in evidence_types and "peak_theory_match" not in evidence_types:
        alternatives.append("structural_resonance")

    # 工况评估存在 ⇒ 提醒载荷波动
    if "speed_condition_assessed" in evidence_types:
        alternatives.append("load_fluctuation")

    # 参考可靠性评估存在 ⇒ 提醒齿轮配置错误
    if "reference_reliability_assessed" in evidence_types:
        alternatives.append("gear_config_input_error")

    # 顶层是齿轮局部故障 ⇒ 提醒"也可能只是正常载波调制"
    if hypothesis_name in {"sun_gear_local_fault", "ring_gear_local_fault", "planet_gear_local_fault"}:
        alternatives.append("carrier_modulation_only")

    # 去重并截断到 4 条(避免 critique panel 过长)
    return list(dict.fromkeys(alternatives))[:4]
