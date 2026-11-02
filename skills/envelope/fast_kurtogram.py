"""skill ``fast_kurtogram``：快速 Kurtogram。

立场：
- 在多尺度网格 (5 层 nperseg) 内寻找最大 kurtosis 频带；
- 比单一 ``spectral_kurtosis`` 更全面，分辨不同时频窗的冲击;
- 输出 ``best_band`` + ``best_kurtosis`` + ``scale_curve`` (各层 best_score);
- evidence_type = ``fast_kurtogram_band``；
- ``does_not_prove`` 与 ``spectral_kurtosis`` 一致；
- limitations：网格分辨率有限，可能漏掉边界附近的最优频带。

PR (envelope refactor P0):
- 原实现只比较 ``nperseg`` 与 ``nperseg/2`` 两点, 远低于经典 Antoni 1/3-octave
  二叉分解的尺度密度;
- 现扩展为 ``nperseg ∈ {256, 512, 1024, 2048, 4096}`` 五层 (受样本数限制时自动裁剪),
  并在 ``scale_curve`` 字段保留各层 best_score 便于报告渲染.

P0-1 (故障诊断分析优化.md, 2026-07-14):
- **退化带排除**: ``best_band_high_hz ≤ max(5×最大调制频率, 200Hz)`` 的层带是
  调制线区本身 (fc/2fc/f_srel 所在低频段), 对包络解调无意义, 不得作为
  ``recommended_band``。S5 事故: nperseg=4096 层把 4.88–14.65Hz (SK=7.22) 推成
  最优带, 而 256 层已指向 7187.5Hz 真实冲击带却被丢弃 → sun 故障漏诊。
- **非退化回退**: 全局最优层退化时, 取 SK 最高的非退化层作 recommended_band。
- **alternative_bands**: 输出 SK 降序前 3 个非退化层带, 供多频带交叉验证
  (impulsiveness_coverage_check / finalize 一致性闸消费)。
"""

from __future__ import annotations

from dsp.spectral_kurtosis import spectral_kurtosis
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import build_analysis_result, build_evidence, finalize_skill_result, load_selected_signal


# 多尺度搜索层. 受 ``min(samples // 4, layer)`` 裁剪以避免 nperseg > 样本数.
_DEFAULT_SCALE_LEVELS: tuple[int, ...] = (256, 512, 1024, 2048, 4096)

# P0-1: 退化带下限的兜底值 (无理论参照时)。调制线区 (fc / f_srel / fs_sun 及其
# 低次谐波) 通常在 <100Hz; 200Hz + 5× 最大调制频率覆盖常见行星箱配置。
_DEGENERATE_FLOOR_FALLBACK_HZ = 200.0
_DEGENERATE_FLOOR_MODULATION_MULTIPLE = 5.0


def _max_modulation_hz(context: SkillExecutionContext) -> float | None:
    """从 theoretical reference 取最大边带候选间距 (无 reference 时返回 None)。"""
    repo = context.repositories.get("theoretical_reference_repository")
    if repo is None:
        return None
    try:
        reference = repo.get_by_session(context.session_id)
    except Exception:  # noqa: BLE001 — reference 缺失不应让 kurtogram 失败
        return None
    if reference is None:
        return None
    values = [
        float(c.value_hz)
        for c in (reference.sideband_candidates or [])
        if getattr(c, "value_hz", None)
    ]
    return max(values) if values else None


class FastKurtogramSkill(BaseSkill):
    action_card = SkillActionCard(
        name="fast_kurtogram",
        description="Multi-scale fast kurtogram band search.",
        diagnostic_intents=["select_demodulation_band"],
        evidence_targets=["fast_kurtogram_band"],
        required_inputs=["signal_selection"],
        outputs=["band"],
        does_not_prove=["fault_present"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)

        # 允许调用方覆写尺度列表 (用于评测 / 单元测试). 默认 5 层
        scale_levels_param = parameters.get("scale_levels")
        if isinstance(scale_levels_param, (list, tuple)) and scale_levels_param:
            scale_levels = tuple(int(x) for x in scale_levels_param if int(x) >= 64)
        else:
            scale_levels = _DEFAULT_SCALE_LEVELS

        # 受样本数限制裁剪: nperseg <= samples // 4 (留至少 4 个 STFT 窗)
        max_nperseg = max(64, int(getattr(data, "size", len(data))) // 4)
        scale_levels = tuple(n for n in scale_levels if n <= max_nperseg)
        if not scale_levels:  # signal 太短, 退化到单层
            scale_levels = (max_nperseg,)

        # P0-1: 退化带下限 —— 高频边不超过该值的带是调制线区本身。
        max_mod = _max_modulation_hz(context)
        degenerate_floor_hz = max(
            _DEGENERATE_FLOOR_MODULATION_MULTIPLE * max_mod if max_mod else 0.0,
            _DEGENERATE_FLOOR_FALLBACK_HZ,
        )

        # 多尺度搜索
        scale_results: dict[int, dict[str, float]] = {}
        for n in scale_levels:
            scale_results[n] = spectral_kurtosis(data, signal.sampling_rate_hz, nperseg=n)

        def _is_degenerate(res: dict[str, float]) -> bool:
            return float(res.get("best_band_high_hz", 0.0) or 0.0) <= degenerate_floor_hz

        global_best_nperseg = max(scale_results, key=lambda k: scale_results[k]["best_score"])
        non_degenerate = {n: r for n, r in scale_results.items() if not _is_degenerate(r)}
        if non_degenerate:
            best_nperseg = max(non_degenerate, key=lambda k: non_degenerate[k]["best_score"])
            recommended_degenerate = False
        else:
            # 全部层都退化 (极端情况): 保留全局最优但降置信, 下游 C1 规则会再标 band_role。
            best_nperseg = global_best_nperseg
            recommended_degenerate = True

        band = dict(scale_results[best_nperseg])
        band["search_levels"] = list(scale_levels)
        band["best_nperseg"] = int(best_nperseg)
        band["degenerate_floor_hz"] = round(degenerate_floor_hz, 2)
        # scale_curve: 每层 (nperseg, best_score, best_center_hz, degenerate) — 报告 / artifact 渲染用
        band["scale_curve"] = [
            {
                "nperseg": int(n),
                "best_score": float(scale_results[n]["best_score"]),
                "best_center_hz": float(scale_results[n]["best_center_hz"]),
                "degenerate": _is_degenerate(scale_results[n]),
            }
            for n in scale_levels
        ]
        if global_best_nperseg != best_nperseg:
            # 留痕: 全局最优层因退化被跳过 (S5 审计诉求)。
            band["global_best_skipped"] = {
                "nperseg": int(global_best_nperseg),
                "best_score": float(scale_results[global_best_nperseg]["best_score"]),
                "band": [
                    float(scale_results[global_best_nperseg].get("best_band_low_hz", 0.0) or 0.0),
                    float(scale_results[global_best_nperseg].get("best_band_high_hz", 0.0) or 0.0),
                ],
                "reason": "degenerate_low_frequency (below degenerate_floor_hz)",
            }
        # PR 1.5: 暴露 BandParameterBuilder 期望的 ``recommended_band`` 字段。
        recommended_band = {
            "low_hz": float(band.get("best_band_low_hz", 0.0) or 0.0),
            "high_hz": float(band.get("best_band_high_hz", 0.0) or 0.0),
            "confidence": 0.3 if recommended_degenerate else 0.74,
        }
        if recommended_degenerate:
            recommended_band["degenerate"] = True
        band["recommended_band"] = recommended_band
        # P0-1: 非退化候选带 (SK 降序, 含 recommended 之外的前 3) — 多频带交叉验证用。
        band["alternative_bands"] = [
            {
                "low_hz": float(r.get("best_band_low_hz", 0.0) or 0.0),
                "high_hz": float(r.get("best_band_high_hz", 0.0) or 0.0),
                "nperseg": int(n),
                "score": float(r["best_score"]),
            }
            for n, r in sorted(non_degenerate.items(), key=lambda kv: -kv[1]["best_score"])
            if n != best_nperseg
        ][:3]
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Compute fast kurtogram candidate band")),
            band,
        )
        evidence = build_evidence(
            context,
            "fast_kurtogram_band",
            self.action_card.name,
            band,
            "candidate_demodulation_band_found",
            0.3 if recommended_degenerate else 0.74,
            self.action_card.does_not_prove,
            ["Fast kurtogram highlights an impulsive band but does not by itself prove a fault."],
            ["Should the selected band be validated with envelope spectrum and peak-to-theory matching?"],
        )
        return finalize_skill_result({"band": band}, analysis, None, [], [evidence])
