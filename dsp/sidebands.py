"""阶段 3：边带模式检测（``dsp.sidebands``）。

给定一组峰 + 中心频率 + 间距，判断 ``center ± k*spacing`` 是否在峰列表中出现。

立场：
- 不做"是否齿轮故障"的推断，仅返回边带统计量；
- ``tolerance_percent`` 默认 2%，但当频率分辨率较粗时自动放宽到峰间距的一半；
- ``symmetry_score`` = 命中数 / 期望数（``2 * max_sideband_order``），仅是**命中率**；
- ``asymmetry_score`` = 左右边带幅值不平衡度 [0,1]，**纯描述性字段，无健康/故障语义**。
  E4 (PoC改进建议): 对顺序相位机型 (Zr mod N ≠ 0，本项目基准机 106 mod 4 = 2)
  健康频谱**天然不对称 + GMF 被抑制** (McFadden & Smith 1985 解释的正是健康行星轮系
  的边带不对称)；"对称=正常"只对 in-phase (Zr mod N = 0) 机型成立。结构健康/违规
  判别一律交给相位类型感知的 ``sideband_rule_checker``，评分层不得依赖本字段路由；
- ``sideband_energy_ratio`` (SER) = 边带幅值和 / 中心(GMF)幅值，常用严重度/定位指标。
- ``combined_score`` 现阶段保持 = ``symmetry_score`` 以维持向后兼容 (P1.4 的
  "故障型重不对称"重定义方向已按 E4 撤销)。
"""
from __future__ import annotations

from schemas.peak_schema import PeakItem


def _peak_amplitude(peak: PeakItem) -> float:
    """取峰幅值；缺失时回退 prominence，再回退 0。"""
    value = getattr(peak, "amplitude", None)
    if value is None:
        value = getattr(peak, "prominence", None)
    try:
        return abs(float(value))
    except (TypeError, ValueError):
        return 0.0


def detect_sidebands(
    peaks: list[PeakItem],
    center_hz: float,
    spacing_hz: float,
    tolerance_percent: float,
    max_sideband_order: int,
) -> dict[str, object]:
    """检测以 ``center_hz`` 为中心、``spacing_hz`` 为间距的边带族。

    返回字段：
    - ``sideband_count``：命中的边带个数（上下边带各算一个）；
    - ``symmetry_score``：命中率，[0, 1]；
    - ``combined_score``：现阶段 = ``symmetry_score``（向后兼容）；
    - ``asymmetry_score``：左右幅值不平衡度 [0, 1]（描述性字段；健康/故障语义
      因相位类型而异，判别交给 sideband_rule_checker，见模块 docstring E4）；
    - ``sideband_energy_ratio``：SER = 边带幅值和 / 中心幅值；
    - ``left_amplitude_sum`` / ``right_amplitude_sum``：上下边带幅值和。
    """
    requested_tolerance = spacing_hz * tolerance_percent / 100.0
    tolerance = requested_tolerance
    if len(peaks) >= 2:
        # 频率分辨率较粗时自动放宽容差，避免 tolerance < 频率分辨率
        peak_positions = sorted({round(peak.x_value, 9) for peak in peaks})
        diffs = [b - a for a, b in zip(peak_positions, peak_positions[1:]) if b > a]
        if diffs:
            tolerance = max(tolerance, min(diffs) * 0.51)

    def _matched_peak(target_hz: float) -> PeakItem | None:
        """target 容差内幅值最大的峰；无命中返回 None。"""
        best: PeakItem | None = None
        best_amp: float | None = None
        for peak in peaks:
            if abs(peak.x_value - target_hz) <= tolerance:
                amp = _peak_amplitude(peak)
                if best_amp is None or amp > best_amp:
                    best = peak
                    best_amp = amp
        return best

    matched_orders = 0
    left_sum = 0.0
    right_sum = 0.0
    asym_num = 0.0
    asym_den = 0.0
    matched_sidebands: list[dict[str, float | int | str]] = []
    for order in range(1, max_sideband_order + 1):
        left_target = center_hz - order * spacing_hz
        right_target = center_hz + order * spacing_hz
        left_peak = _matched_peak(left_target)
        right_peak = _matched_peak(right_target)
        left_amp = _peak_amplitude(left_peak) if left_peak is not None else None
        right_amp = _peak_amplitude(right_peak) if right_peak is not None else None
        left_match = left_peak is not None
        right_match = right_peak is not None
        if left_match or right_match:
            matched_orders += int(left_match) + int(right_match)
        if left_match:
            matched_sidebands.append(
                {
                    "order": order,
                    "side": "left",
                    "target_hz": float(left_target),
                    "matched_peak_hz": float(left_peak.x_value) if left_peak is not None else 0.0,
                    "amplitude": float(left_amp or 0.0),
                }
            )
        if right_match:
            matched_sidebands.append(
                {
                    "order": order,
                    "side": "right",
                    "target_hz": float(right_target),
                    "matched_peak_hz": float(right_peak.x_value) if right_peak is not None else 0.0,
                    "amplitude": float(right_amp or 0.0),
                }
            )
        lv = left_amp or 0.0
        rv = right_amp or 0.0
        left_sum += lv
        right_sum += rv
        asym_num += abs(lv - rv)
        asym_den += lv + rv

    symmetry_score = matched_orders / max(2 * max_sideband_order, 1)
    asymmetry_score = (asym_num / asym_den) if asym_den > 0 else 0.0
    center_match = _matched_peak(center_hz)
    center_amp = _peak_amplitude(center_match) if center_match is not None else 0.0
    sideband_energy_ratio = ((left_sum + right_sum) / center_amp) if center_amp > 0 else 0.0
    return {
        "sideband_count": matched_orders,
        "symmetry_score": symmetry_score,
        "combined_score": symmetry_score,
        "asymmetry_score": asymmetry_score,
        "sideband_energy_ratio": sideband_energy_ratio,
        "left_amplitude_sum": left_sum,
        "right_amplitude_sum": right_sum,
        "center_matched": center_match is not None,
        "center_peak_hz": float(center_match.x_value) if center_match is not None else None,
        "center_amplitude": center_amp,
        "requested_tolerance_hz": requested_tolerance,
        "effective_tolerance_hz": tolerance,
        "tolerance_was_relaxed": tolerance > requested_tolerance,
        "matched_sidebands": matched_sidebands,
    }
