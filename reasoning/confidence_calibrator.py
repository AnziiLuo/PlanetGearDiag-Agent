"""阶段四:置信度校准器。

把 ``hypothesis_score``、反证数、独立支持域数三者映射为 confidence_level。
当前实现非常简洁(3 档:high/medium/low),更细的 6 档版本(very_low → high)在
``core/scoring.py`` 中提供。

P2 (故障诊断分析优化.md): 阈值不再硬编码 —— 从 ``configs/confidence_rules.yaml``
的 ``confidence_levels`` 段读取, yaml 缺失时回落历史默认值。反证判据语义为
"未被解释的反证数" —— mapper 层已解释/弱化的边 (E6 对称 ×0.5、C3 ×0.3) 不以
全额计入, 且 P0-3 撤掉了 baseline 全局峭度反驳边, high 不再被"永远在场的
弱反证"结构性封死。

阶段 4 的核心约束:
- 单证据 high confidence ⇒ 不允许;由 contradiction_detector 报警再 downgrade。
- 高分但有 high severity 反证 ⇒ 至少降一级。
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_DEFAULT_THRESHOLDS: dict[str, float] = {
    "high_min_score": 0.70,
    "medium_min_score": 0.40,
    "high_min_support_domains": 2,
    "high_max_unexplained_contradictions": 0,
}


@lru_cache(maxsize=1)
def _thresholds() -> dict[str, float]:
    """从 configs/confidence_rules.yaml 读阈值; 任何异常回落默认值。"""
    out = dict(_DEFAULT_THRESHOLDS)
    try:
        import yaml

        path = Path(__file__).resolve().parents[1] / "configs" / "confidence_rules.yaml"
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        levels = cfg.get("confidence_levels") or {}
        high = levels.get("high") or {}
        medium = levels.get("medium") or {}
        if isinstance(high.get("min_score"), (int, float)):
            out["high_min_score"] = float(high["min_score"])
        if isinstance(medium.get("min_score"), (int, float)):
            out["medium_min_score"] = float(medium["min_score"])
        if isinstance(high.get("min_independent_evidence_count"), (int, float)):
            out["high_min_support_domains"] = int(high["min_independent_evidence_count"])
        if isinstance(high.get("max_unexplained_contradictions"), (int, float)):
            out["high_max_unexplained_contradictions"] = int(high["max_unexplained_contradictions"])
    except Exception:  # noqa: BLE001 — 配置问题不应让评分崩溃
        pass
    return out


def calibrate_confidence(
    score: float,
    contradiction_count: int,
    support_domain_count: int,
    *,
    coverage: dict | None = None,
) -> str:
    """根据评分、未解释反证数、独立支持域数返回 high / medium / low。

    high 的判定 (阈值来自 confidence_rules.yaml, 缺省 0.70/0/2):
    - score >= high.min_score
    - contradiction_count <= high.max_unexplained_contradictions
    - 独立支持域数 >= high.min_independent_evidence_count

    medium 的判定: score >= medium.min_score (缺省 0.40)。其余: low。

    D2 (R6) coverage-aware 降级 —— 仅在三档判定为 high 时再过一道覆盖闸:
    ``coverage`` (可选) 给出诊断覆盖状态, 关键频带未覆盖或具体局部故障缺独立佐证时, high → medium:
    - ``gmf_band_envelope_done`` 与 ``resonance_demod_done`` 均 False: 关键解调带未覆盖,
      齿轮局部故障与 carrier_modulation_only 均不得 high;
    - ``is_specific_local_fault`` 为 True 但缺 ``member_specific_peak_found`` / ``tach_or_order_available``
      / ``tsa_available`` / ``repeatability_checked``: 单凭调制证据不得把具体齿面故障判到 high。
    """
    th = _thresholds()
    if (
        score >= th["high_min_score"]
        and contradiction_count <= th["high_max_unexplained_contradictions"]
        and support_domain_count >= th["high_min_support_domains"]
    ):
        if coverage is not None:
            if not (coverage.get("gmf_band_envelope_done") or coverage.get("resonance_demod_done")):
                return "medium"
            if coverage.get("is_specific_local_fault") and not (
                coverage.get("member_specific_peak_found")
                or coverage.get("tach_or_order_available")
                or coverage.get("tsa_available")
                or coverage.get("repeatability_checked")
            ):
                return "medium"
        return "high"
    if score >= th["medium_min_score"]:
        return "medium"
    return "low"


# D2: 视为"成员定位锚点"的局部故障假设集 (与 hypothesis_agent._LOCAL_FAULTS 对齐)。
_LOCAL_FAULT_NAMES = {
    "sun_gear_local_fault",
    "ring_gear_local_fault",
    "planet_gear_local_fault",
    "planet_bearing_fault",
}


def build_session_coverage(evidences) -> dict:
    """D2: 从 session 全量 evidence 计算会话级覆盖状态 (供 calibrate_confidence 的 coverage 闸)。

    确定性路径 (HypothesisAgent) 与 PoC LLM 调分后的重校准 (AgenticController) 共用此函数,
    保证两条路径对"关键解调带是否覆盖"的判断一致, 避免 PoC 重算 confidence 时绕开 D2。
    返回的 dict 只含会话级字段; 调用方按假设补 ``is_specific_local_fault`` /
    ``member_specific_peak_found`` 后再喂 calibrate_confidence。
    """
    evs = list(evidences or [])

    def etype(ev) -> str:
        return getattr(ev, "evidence_type", "") or ""

    def observed(ev) -> dict:
        obs = getattr(ev, "observed", None)
        return obs if isinstance(obs, dict) else {}

    return {
        "gmf_band_envelope_done": any(
            etype(ev) in {"envelope_periodic_impulse", "squared_envelope_periodic_impulse"}
            and observed(ev).get("band_role") == "gmf_modulation_band"
            for ev in evs
        ),
        "resonance_demod_done": any(etype(ev) == "resonance_demodulation" for ev in evs),
        # 修法一 (固定覆盖链问题分析 §11): 排除理论参照类证据 —— 原 '"order" in etype'
        # 会被每个 session 都有的 order_reference (理论表行, 非阶次域实测) 满足,
        # 使 D2 的成员判别闸对 tach/order 维度形同虚设。
        "tach_or_order_available": any(
            "order" in etype(ev) and "reference" not in etype(ev) for ev in evs
        ),
        "tsa_available": any(("tsa" in etype(ev) or "synchronous" in etype(ev)) for ev in evs),
        "repeatability_checked": False,
    }
