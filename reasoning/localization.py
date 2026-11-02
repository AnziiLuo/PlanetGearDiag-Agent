"""Deterministic presentation of registered system text, without rewriting records.

Unknown text is retained. Identifiers, numerical values, raw user inputs, retrieval
sources and audit messages are never translated by the payload adapter.
"""
from __future__ import annotations

import re
from string import Formatter
from typing import Any, Literal

Language = Literal["zh", "en"]

# Exact pairs also serve as the vocabulary inside parameterized system messages.
_PAIRS = [
    ("太阳轮局部齿损伤或剥落。", "Sun gear local tooth damage or spall."),
    ("齿圈局部齿损伤或分布式损伤。", "Ring gear local tooth damage or distributed damage."),
    ("具有调制与重复特征的行星轮局部缺陷。", "Planet gear local defect with modulation and repetition."),
    ("行星轴承或滚动体缺陷。", "Planet bearing or rolling element defect."),
    ("无局部故障的正常行星架相关调制。", "Normal carrier-related modulation without localized fault."),
    ("载荷变化引发调制，无局部故障。", "Load variation causing modulation without localized fault."),
    ("传感器安装松动或安装引入的伪影。", "Sensor mounting looseness or installation artifact."),
    ("结构共振或传递路径放大。", "Structural resonance or transfer-path amplification."),
    ("润滑相关异常响应。", "Lubrication-related abnormal response."),
    ("转速参考、转速计或阶次参考不可靠。", "Speed reference, tachometer, or order reference is unreliable."),
    ("所提供的齿轮箱几何参数或构件标识不可靠。", "Provided gearbox geometry or member designation is unreliable."),
    ("观测信号由非行星或外部激励主导。", "Observed signal is dominated by non-planetary or external excitation."),
    ("分布式齿轮磨损或整体啮合退化，无局部剥落。", "Distributed gear wear or generalized mesh degradation without a localized spall."),
    ("无法归属于局部齿故障的轴系、联轴器、偏心、不对中或幽灵阶次调制。", "Shaft, coupling, eccentricity, misalignment, or ghost-order modulation not attributable to a local tooth fault."),
    ("输入轴或太阳轮几何偏差：偏心、跳动、不对中或浮动太阳轮径向运动产生fs频率幅值调制，无齿级冲击。", "Input-shaft or sun-gear geometric deviation: eccentricity, runout, misalignment, or floating-sun radial motion producing fs-rate AM without tooth-level impacts."),
    ("行星间载荷分配不均（行星架销孔位置误差、行星轮尺寸不一致、浮动太阳轮补偿不足）破坏顺序相位对称性，产生违反I&K规则的fc间距边带能量，无构件唯一故障谱线或冲击共振频带。", "Unequal load sharing among planets (carrier pinhole position error, planet size mismatch, insufficient floating-sun compensation): breaks sequential phasing symmetry, producing I&K rule-violating sideband energy at fc spacing without member-unique fault lines or impulsive resonance bands."),
    ("变速工况削弱仅依赖FFT对特定齿轮结论的支持。", "Variable-speed condition weakens FFT-only support for a gear-specific conclusion."),
    ("特定齿轮结论依赖可靠性较低的物理参考。", "Gear-specific conclusion relies on low-reliability physical reference."),
    ("包络/PSD 中的周期峰是否在阶次域中仍然稳定?", "Do periodic peaks in the envelope/PSD remain stable in the order domain?"),
    ("证据是否在多个分段中稳定重复出现?", "Does the evidence repeat consistently across multiple segments?"),
    ("包络谱所选解调带是否可靠(spectral kurtosis / fast kurtogram)?", "Is the envelope demodulation band reliable (spectral kurtosis / fast kurtogram)?"),
    ("同步平均(TSA)是否能强化局部冲击证据?", "Can synchronous averaging (TSA) strengthen local impulse evidence?"),
    ("是否存在轴承理论频率参考?", "Are theoretical bearing-frequency references available?"),
    ("数据上下文(转速/工况/通道)是否完整?", "Is the data context (speed / operating condition / channel) complete?"),
    ("是否检查过替代原因(载荷波动 / 共振 / 传感器松动)?", "Have alternative causes (load fluctuation / resonance / sensor looseness) been checked?"),
    ("时域冲击性或高阶统计异常(峰度、Crest 等)", "Time-domain impulsiveness or abnormal higher-order statistics (kurtosis, Crest, etc.)"),
    ("GMF 附近存在边带结构", "Sideband structure near the GMF"),
    ("倒谱中出现边带间隔对应的峰", "Cepstral peaks corresponding to sideband spacings"),
    ("包络谱中存在周期性冲击峰", "Periodic impulse peaks in the envelope spectrum"),
    ("阶次包络谱中稳定周期冲击阶次", "Stable periodic impulse orders in the order-envelope spectrum"),
    ("阶次域峰簇", "Order-domain peak families"),
    ("同步平均结构或残差特征", "Synchronous-average structure or residual features"),
    ("频/阶次峰值与理论参考匹配", "Frequency/order peaks match theoretical references"),
    ("持久 PSD 峰簇", "Persistent PSD peak families"),
    ("稳定的谐波族结构", "Stable harmonic-family structure"),
    ("谱峭度选出的高峭度频带", "High-kurtosis band selected by spectral kurtosis"),
    ("Fast Kurtogram 选出的最优解调带", "Demodulation band selected by Fast Kurtogram"),
    ("GMF 边带对称性指标", "GMF sideband symmetry indicator"),
    ("边带间距估计", "Sideband spacing estimate"),
    ("平方包络谱中周期冲击", "Periodic impulses in the squared-envelope spectrum"),
    ("TSA 残差指标(故障/局部异常分数)", "TSA residual indicator (fault/local anomaly score)"),
    ("TSA 残差时域波形", "TSA residual time waveform"),
    ("TSA 差分信号(强调局部偏差)", "TSA difference signal (emphasizing local deviations)"),
    ("啮合同步平均结构", "Gearmesh synchronous-average structure"),
    ("候选冲击频带", "Candidate impulsive band"),
    ("跨时间/跨段特征呈现持续趋势", "Persistent feature trend across time/segments"),
    ("相对基线出现可解释的特征偏离", "Interpretable feature deviation from baseline"),
    ("齿轮状态指标(FM4/NA4 类或简化指标)异常", "Abnormal gear-condition indicator (FM4/NA4 or simplified indicator)"),
    ("物理参照系可用", "Physical references are available"),
    ("参考可靠性评估完成", "Reference reliability assessment completed"),
    ("工况(速度变化)评估完成", "Operating-condition (speed variation) assessment completed"),
    ("存在可用 tachometer 上下文", "Usable tachometer context is available"),
    ("无假设可审查。", "No hypotheses to review."),
    ("检测到过度解释告警,需结合多证据/反证审查。", "Overclaim warnings detected; review supporting and contradicting evidence."),
    ("缺少可用 tachometer / phase reference", "No usable tachometer / phase reference."),
    ("数据质量较差,需要先补数据或重新采样", "Data quality is poor; acquire additional data or resample first."),
    ("基于缺失证据自动生成", "Generated from missing evidence."),
    ("下一步检查", "Next examination"),
    ("M1/E1: envelope 峰按 matched_reference 分流 + 族形态路由 (未匹配峰不计入具体故障)", "M1/E1: route envelope peaks by matched_reference and family shape (unmatched peaks do not support a specific fault)"),
    ("修法三: gmf per_spacing 判别分流 (主导间距归属决定支持对象)", "Rule 3: discriminate gmf per_spacing (dominant spacing determines the supported candidate)"),
    ("peak_theory_match: 仅 GMF 中心线匹配, 无成员唯一线 —— 不支持任何具体故障 (P1-1)", "peak_theory_match: only the GMF centerline matches; no member-unique line, so no specific fault is supported (P1-1)"),
    ("P1-1: peak_theory_match 按 grouped_matches 参照归属分流 (GMF 中心线不定位成员)", "P1-1: route peak_theory_match by grouped_matches references (the GMF centerline does not localize a member)"),
    ("P1-1: cepstral 间距按 matched_spacings 参照归属分流", "P1-1: route cepstral spacings by matched_spacings references"),
    ("E6-symmetric: 冲击性证据对局部故障统一记弱反证 (×0.5); 时变传递路径/啮合线稀释均可抹平冲击", "E6-symmetric: impulsiveness evidence contributes weak counterevidence for all local faults (×0.5); time-varying paths or mesh-line dilution can obscure impulses"),
    ("C3: tacholess TSA 的冲击缺席受相位漂移抹平, 反证权重 ×0.3", "C3: phase drift can obscure impulses in tacholess TSA; counterevidence weight ×0.3"),
    ("齿轮构型正确", "gear_config_is_correct"),
    ("转速曲线可靠", "speed_profile_is_reliable"),
    ("行星通过假设成立", "planet-pass assumptions"),
    ("行星架参考可靠", "carrier_reference_is_reliable"),
    ("工况可能变化", "operating_condition_changes_possible"),
    ("传感器安装状态未知", "sensor_installation_unknown"),
    ("可能存在共振", "resonance_possible"),
    ("润滑状态未知", "lubrication_state_unknown"),
    ("可能缺少转速计", "tachometer_may_be_absent"),
    ("人工输入构型", "manual_configuration_input"),
    ("可能存在外部激励", "external_sources_possible"),
    ("具备基线或趋势信息", "baseline_or_trend_context_available"),
    ("工况可比", "operating_condition_comparable"),
    ("具备轴阶次或转速参考", "shaft_order_or_speed_reference_available"),
    ("行星轮数量正确", "planet_count_is_correct"),
    ("GMF相关证据", "GMF-related evidence"),
    ("阶次域重复性", "order-domain repeatability"),
    ("分段重复性", "segment repeatability"),
    ("行星同步TSA证据", "planet-synchronous TSA evidence"),
    ("阶次包络重复性", "order-envelope repetition"),
    ("冲击包络证据", "impulsive envelope evidence"),
    ("阶次包络支持", "order-envelope support"),
    ("行星架频率匹配", "carrier-frequency matching"),
    ("局部故障证据缺席", "absence of local-fault evidence"),
    ("转速/载荷变化信息", "speed/load variation context"),
    ("非理论频率的宽带冲击证据", "non-theoretical broad-band impulsive evidence"),
    ("无理论匹配的冲击频带证据", "impulsive band evidence without theory match"),
    ("宽带非特异冲击或摩擦证据", "broad non-specific impulsive or friction evidence"),
    ("转速计质量反证", "tach quality contradiction"),
    ("阶次域/时域不一致", "order/time-domain inconsistency"),
    ("参考可靠性警告", "reference reliability warnings"),
    ("几何构型不一致", "geometry inconsistency"),
    ("理论匹配较差", "poor theory match"),
    ("宽带不匹配", "broad-band mismatch"),
    ("可比工况下的基线偏差", "baseline deviation under comparable operating condition"),
    ("跨时间或分段的特征趋势", "feature trend across time or segments"),
    ("1x轴频/阶次调制证据", "1x shaft/order modulation evidence"),
    ("与啮合边带交叉核对", "cross-check against gear mesh sidebands"),
    ("fs（太阳轮绝对转频）边带族", "fs (sun absolute rotation) sideband family"),
    ("族形态判别（单调衰减与Np增强）", "family shape discrimination (monotonic decay vs Np-enhanced)"),
    ("I&K相位规则违反能量比", "I&K phasing-rule violation energy ratio"),
    ("各行星TSA幅值离散度", "per-planet TSA amplitude dispersion"),
    ("阶次域验证", "order-domain verification"),
    ("行星相关阶次/频率匹配", "planet-related order/frequency match"),
    ("多分段重复性", "multi-segment repeatability"),
    ("TSA或阶次域支持", "TSA or order-domain support"),
    ("齿圈相关调制", "ring-related modulation"),
    ("轴承几何/频率参考", "bearing geometry/frequency reference"),
    ("包络/阶次包络匹配", "envelope/order envelope match"),
    ("齿轮假设缺少啮合/阶次/包络/TSA支持。", "Gear-specific hypothesis lacks mesh/order/envelope/TSA support."),
    ("包络峰未匹配理论啮合/边带参考，削弱局部齿轮故障结论。", "Envelope peaks do not match theoretical mesh/sideband references; this weakens a local gear fault conclusion."),
    ("局部齿轮故障假设缺少跨域佐证。", "Local gear fault hypothesis lacks cross-domain corroboration."),
]

_TEMPLATES = [
    ("假设 {name} 当前缺少 {missing}", "Hypothesis {name} currently lacks {missing}"),
    ("{name} 的 confusing factor", "Confounding factor for {name}"),
    ("{name} 当前 confidence=high 但仅有 {count} 条支持证据,需更多独立证据", "{name} has confidence=high but only {count} supporting records; more independent evidence is needed"),
    ("{name} 评分 {score} 但无支持证据", "{name} has score {score} but no supporting evidence"),
    ("{name} 缺少阶次域验证;若无 tachometer 需先补数据", "{name} lacks order-domain verification; obtain data first if no tachometer is available"),
    ("当前最强假设: {name} (score={score}, confidence={confidence})。", "Leading hypothesis: {name} (score={score}, confidence={confidence})."),
    ("存在 {count} 条反证。", "There are {count} counterevidence records."),
    ("E1: planet 族加成 (completeness={n}, 2x_strong=True, rel_amp={amp})", "E1: planet family bonus (completeness={n}, 2x_strong=True, rel_amp={amp})"),
    ("修法五-A2: planet 族无 two_x_strong (shape={shape}) → 几何偏差改道; planet 峰支持 ×0.6 (completeness={n})", "Rule 5-A2: planet family lacks two_x_strong (shape={shape}) → route to geometric deviation; planet peak support ×0.6 (completeness={n})"),
    ("E7: fs 倍频族 → input_shaft_or_sun_geometric_deviation (completeness={n}, shape={shape})", "E7: fs harmonic family → input_shaft_or_sun_geometric_deviation (completeness={n}, shape={shape})"),
    ("E1: {name} np_enhanced 族加成 → {target} (completeness={n})", "E1: {name} np_enhanced family bonus → {target} (completeness={n})"),
    ("E7: {name} 单调衰减族 → 几何偏差; sun 局部支持 ×0.6", "E7: {name} monotonically decaying family → geometric deviation; sun local support ×0.6"),
    ("E2: {n} 个非 carrier 族存在, carrier_modulation_only 支持 ×0.75", "E2: {n} non-carrier families present; carrier_modulation_only support ×0.75"),
    ("{type}: top_peaks 无匹配理论参考, 仅记为 envelope activity, 不支持任何具体故障 (M1)", "{type}: top_peaks have no theoretical reference match; record envelope activity only, without support for a specific fault (M1)"),
    ("per-planet TSA RMS 离散度 CV={cv} ≥ 0.25 → 载荷分配不均第二支持域", "per-planet TSA RMS dispersion CV={cv} ≥ 0.25 → second support domain for unequal load sharing"),
    ("E2: {type} 显示多个非 carrier 参照族命中, carrier_modulation_only 支持 ×{discount}", "E2: {type} matches multiple non-carrier reference families; carrier_modulation_only support ×{discount}"),
    ("{type} 对具体故障 {name} 强度被截断为 {ceiling}", "{type} support strength for specific fault {name} is capped at {ceiling}"),
]


def _compile(template: str) -> re.Pattern:
    pieces = []
    for literal, field, _, _ in Formatter().parse(template):
        pieces.append(re.escape(literal))
        if field:
            # Values in these system templates are identifiers or numeric
            # literals, not arbitrary prose that happens to contain a phrase.
            if field in {"name", "type", "target", "shape", "confidence"}:
                value_pattern = r"[A-Za-z0-9_+.*()/\-]+"
            elif field in {"count", "score", "n", "amp", "cv", "discount", "ceiling"}:
                value_pattern = r"[0-9.eE+\-]+"
            else:
                value_pattern = r".+?"
            pieces.append(f"(?P<{field}>{value_pattern})")
    return re.compile("".join(pieces), re.DOTALL)


_EXACT = {"en": dict(_PAIRS), "zh": {en: zh for zh, en in _PAIRS}}
_RULES = {
    "en": [(_compile(zh), en) for zh, en in _TEMPLATES],
    "zh": [(_compile(en), zh) for zh, en in _TEMPLATES],
}


def localize_system_text(text: str, language: Language = "zh") -> str:
    """Translate only registered complete strings/templates; no arbitrary prose."""
    if language not in _EXACT:
        raise ValueError("language must be zh or en")
    if text in _EXACT[language]:
        return _EXACT[language][text]
    for pattern, replacement in _RULES[language]:
        match = pattern.fullmatch(text)
        if match:
            return replacement.format(**{
                key: _EXACT[language].get(value, value)
                for key, value in match.groupdict().items()
            })
    return text


# These subtrees contain historical model/user/source material, never templates.
_RAW_FIELDS = frozenset({
    "agent_messages", "agent_steps", "reasoning_messages_by_type", "reasoning_timeline",
    "raw_text", "raw_response", "thought", "finding", "findings", "content",
    "user_instructions", "goal", "query", "question", "question_text", "answer",
    "citations", "rag_claims", "asset", "signals", "original_text", "source_text",
    "llm_adjustments", "interpretation_adjustments", "audit", "tool_calls",
})
_TEXT_FIELDS = frozenset({
    "description", "assumptions", "missing_evidence", "rationale", "edge_rationale",
    "message", "reason", "summary", "warnings", "quality_flags", "limitations",
    "overclaim_warnings", "missing_context_warnings", "next_best_questions",
    "error", "hint", "note", "followup_actions", "hallucination_details", "warning",
})


def localize_system_payload(payload: Any, language: Language = "zh") -> Any:
    """Return a localized view; do not mutate payload, IDs, scores or audit data."""
    if language not in _EXACT:
        raise ValueError("language must be zh or en")

    def visit(value: Any, translate: bool = False) -> Any:
        if isinstance(value, str):
            return localize_system_text(value, language) if translate else value
        if isinstance(value, list):
            return [visit(item, translate) for item in value]
        if isinstance(value, tuple):
            return tuple(visit(item, translate) for item in value)
        if isinstance(value, dict):
            return {
                key: item if key in _RAW_FIELDS else visit(item, key in _TEXT_FIELDS)
                for key, item in value.items()
            }
        return value

    return visit(payload, isinstance(payload, str))
