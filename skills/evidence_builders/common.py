"""Evidence Builder 公共工具（``skills.evidence_builders.common``）。

25+ 个 skill 共用同一套"读信号 → 算结果 → 生成 artifact /
peak_table / evidence"的流水线，本模块把通用步骤抽出，避免每个 skill
重复 100 行样板代码。

提供的 helper：
- ``load_selected_signal``：根据 SignalSelection 读取信号；
- ``build_analysis_result``：构造 AnalysisResult（含 ID / summary）；
- ``build_peak_table``：从峰列表构造 PeakTable（空时返回 None）；
- ``build_plot_artifact``：调用 ``dsp.artifacts.save_line_plot`` 保存 PNG；
- ``build_evidence``：构造 EvidenceObject（强制 does_not_prove + limitations）；
- ``finalize_skill_result``：把上述所有产物打包成 SkillResult。

立场：每个 skill 都通过本模块产出 evidence，保证：
1. EvidenceObject.does_not_prove 字段必填；
2. 大数组通过 artifact 落盘，数据库只存指针；
3. AnalysisResult.peak_table_id 与 PeakTable.peak_table_id 一致。

按 evidence_type 分组的细粒度 builder 在同目录下：
- time_domain_evidence.py / spectral_evidence.py / sideband_evidence.py
- envelope_evidence.py / order_evidence.py / tsa_evidence.py
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from core.config import get_settings
from core.ids import new_analysis_result_id, new_peak_table_id, new_evidence_id
from data.preprocessing.segment_reader import SegmentReader
from data.preprocessing.signal_reader import SignalReader
from db.repositories.segment_repository import SegmentRepository
from dsp.artifacts import save_line_plot
from schemas.analysis_schema import AnalysisResult, SignalSelection
from schemas.artifact_schema import ArtifactRecord
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.peak_schema import PeakTable
from schemas.signal_schema import SignalRecord
from skills.base_skill import SkillExecutionContext
from skills.skill_result import SkillResult


def load_selected_signal(context: SkillExecutionContext, parameters: dict[str, object]) -> tuple[SignalRecord, np.ndarray, SignalSelection]:
    """从 parameters['signal_selection'] 读取目标信号。

    返回 ``(SignalRecord, ndarray, SignalSelection)``。其中 ndarray 是已经按
    通道 + 分段切片的一维数组（``np.float64``）。
    缺 signal_selection / 信号 / 通道 / 分段 → 抛 ValueError，由 SignalAgent 捕获。
    """
    selection_raw = parameters.get("signal_selection")
    if not isinstance(selection_raw, dict):
        raise ValueError("signal_selection is required")
    selection = SignalSelection.model_validate(selection_raw)
    signal_repo = context.repositories["signal_repository"]
    signal = signal_repo.get(selection.signal_id)
    if signal is None:
        raise ValueError(f"signal not found: {selection.signal_id}")
    object_store = context.repositories["object_store"]
    segment_repo = context.repositories["segment_repository"]
    # SegmentReader 把"signal + channel + segment"封装成一维 ndarray
    reader = SegmentReader(SignalReader(object_store), segment_repo)
    data = reader.read(signal=signal, channel_name=selection.channel_name, segment_id=selection.segment_id)
    return signal, np.asarray(data, dtype=float), selection


def build_analysis_result(
    context: SkillExecutionContext,
    signal: SignalRecord,
    selection: SignalSelection,
    skill_name: str,
    diagnostic_question: str,
    summary: dict[str, object],
) -> AnalysisResult:
    """构造 AnalysisResult；ID 自动生成；artifact_ids/peak_table_id 由 finalize 填充。"""
    return AnalysisResult(
        analysis_result_id=new_analysis_result_id(),
        session_id=context.session_id,
        signal_id=signal.signal_id,
        skill_name=skill_name,
        diagnostic_question=diagnostic_question,
        signal_selection=selection,
        summary=summary,
    )


def build_peak_table(
    analysis_result: AnalysisResult,
    x_unit: str,
    peaks: list,
) -> PeakTable | None:
    """从峰列表构造 PeakTable；峰为空时返回 None（不入库）。"""
    if not peaks:
        return None
    return PeakTable(
        peak_table_id=new_peak_table_id(),
        session_id=analysis_result.session_id,
        signal_id=analysis_result.signal_id,
        analysis_result_id=analysis_result.analysis_result_id,
        x_unit=x_unit,
        peaks=peaks,
    )


@dataclass(frozen=True)
class FrequencyReference:
    """One frequency reference with its own absolute matching tolerance."""

    name: str
    value_hz: float
    kind: str
    tolerance_hz: float
    quality: str


def _positive_float(value: Any) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if out > 0.0 else None


# B1: 猎齿频率是"装配重复接触"低频指纹, 不是边带间距 —— 参与直接匹配,
# 但不作 spacing / 不展开谐波族 / 不进 min_spacing (否则 ~0.4Hz 会把低频参照
# 网格搅密, 邻近守卫把 carrier 等主参照容差勒到分辨率以下, 反而破坏匹配)。
_NON_SPACING_REFERENCE_NAMES = {"hunting_tooth_frequency"}


def _sideband_spacing_candidates(reference: Any, *, names: set[str] | None = None) -> list[tuple[str, float]]:
    rows: list[tuple[str, float]] = []
    for candidate in getattr(reference, "sideband_candidates", []) or []:
        name = str(getattr(candidate, "name", "") or "")
        value = _positive_float(getattr(candidate, "value_hz", None))
        if not name or value is None:
            continue
        if names is not None and name not in names:
            continue
        rows.append((name, value))
    return rows


def _min_sideband_spacing_hz(reference: Any) -> float | None:
    values = [
        value
        for name, value in _sideband_spacing_candidates(reference)
        if value > 0.0 and name not in _NON_SPACING_REFERENCE_NAMES
    ]
    return min(values) if values else None


def min_reference_gap_hz(reference: Any) -> float | None:
    """C2 (PoC改进建议): 全参照集(基础候选 + 派生族/组合音)的最小相邻间距。

    与 ``_min_sideband_spacing_hz`` (最小间距**值**, 用于 GMF 中心容差守卫)
    语义不同: 本函数回答"要把最近的两条参照分开, 频率分辨率必须多细" ——
    (fs−fc) vs 2fp 差 0.84Hz、planet vs 3×carrier 差 0.14Hz 这类判别的
    分辨率需求由它驱动 (nperseg 推断 / resolution quality)。
    不含 mesh 边带网格 (那是匹配容差守卫的职责) 与非间距参照 (猎齿)。
    """
    base = [
        (name, value)
        for name, value in _sideband_spacing_candidates(reference)
        if name not in _NON_SPACING_REFERENCE_NAMES
    ]
    values = [value for _, value in base]
    values.extend(value for _, value, _ in _derived_spacing_candidates(base))
    ordered = sorted(v for v in values if v > 0.0)
    gaps = [b - a for a, b in zip(ordered, ordered[1:]) if b - a > 1e-9]
    return min(gaps) if gaps else None


def _reference_tolerance_hz(
    target_hz: float,
    *,
    tolerance_percent: float,
    min_sideband_spacing_hz: float | None,
    sideband_guard_ratio: float,
    center_tolerance_percent: float | None,
    frequency_resolution_hz: float | None,
) -> tuple[float, str]:
    """Return an absolute tolerance for one reference.

    ``center_tolerance_percent`` caps the historical broad percentage tolerance.
    ``sideband_guard_ratio`` caps every mesh-centered reference below half the
    closest sideband spacing, so center GMF windows cannot swallow GMF +/- fc.
    """
    percent = float(tolerance_percent)
    if center_tolerance_percent is not None:
        percent = min(percent, float(center_tolerance_percent))
    tol = abs(target_hz) * max(percent, 0.0) / 100.0
    quality = "percent"
    if frequency_resolution_hz is not None and frequency_resolution_hz > 0:
        # A peak cannot be located more finely than the displayed bin spacing.
        # Still cap below the sideband guard so we do not merge adjacent families.
        tol = max(tol, float(frequency_resolution_hz))
        quality = "resolution_guarded"
    if min_sideband_spacing_hz is not None and min_sideband_spacing_hz > 0 and sideband_guard_ratio > 0:
        guarded = float(min_sideband_spacing_hz) * float(sideband_guard_ratio)
        if tol > guarded:
            tol = guarded
            quality = "sideband_guarded"
        if frequency_resolution_hz is not None and frequency_resolution_hz > guarded:
            quality = "ambiguous_resolution"
    return max(tol, 0.0), quality


def _value_exists(value: float, existing: Any, rel_tol: float = 1e-3) -> bool:
    for other in existing:
        try:
            o = float(other)
        except (TypeError, ValueError):
            continue
        if o > 0 and abs(value - o) <= rel_tol * max(value, o):
            return True
    return False


def _derived_spacing_candidates(
    base_candidates: list[tuple[str, float]],
    *,
    expand_harmonics: int = 5,
    include_combinations: bool = True,
) -> list[tuple[str, float, str]]:
    """B1 (PoC改进建议): 从基础候选派生 fs 绝对转频 / 谐波族 / 组合音。

    - ``sun_rotation_abs`` = |sun_rel_carrier| + |carrier| (ring 固定运动学恒等式);
    - 谐波族 k=2..``expand_harmonics``: **全部**基础候选 + sun_rotation_abs
      (谐波族完整性是"局部故障 vs 偶发单峰"的第一判据; carrier 族缺席曾把
      3×carrier=7.29Hz 误标成 planet_local_fault, 见 D4 实证);
    - ``include_combinations``: 组合音 ±{1,2}×carrier (Feng-Zuo 调制卷积预测)。
    与既有候选值重复 (rel 1e-3) 的派生项跳过 (如 planet 2x ≡ planet_local_fault_2x)。
    """
    candidate_map = {name: value for name, value in base_candidates}
    existing_values = [v for _, v in base_candidates]
    derived: list[tuple[str, float, str]] = []

    sun_rel = candidate_map.get("sun_relative_to_carrier")
    carrier = candidate_map.get("carrier_frequency")
    sun_abs: float | None = None
    if sun_rel and carrier:
        sun_abs = abs(sun_rel) + abs(carrier)
        if not _value_exists(sun_abs, existing_values):
            derived.append(("sun_rotation_abs", sun_abs, "derived_kinematic"))
            existing_values.append(sun_abs)

    family_bases: list[tuple[str, float | None]] = [
        *[(name, value) for name, value in base_candidates if name not in _NON_SPACING_REFERENCE_NAMES],
        ("sun_rotation_abs", sun_abs),
    ]
    max_k = max(1, int(expand_harmonics))
    for name, base in family_bases:
        if not base:
            continue
        for k in range(2, max_k + 1):
            value = base * k
            if _value_exists(value, existing_values):
                continue
            derived.append((f"{name}_family_{k}x", value, "derived_family"))
            existing_values.append(value)
    if include_combinations and carrier:
        for name, base in family_bases:
            if not base or name == "carrier_frequency":
                continue
            for m in (1, 2):
                for sign, sign_label in ((1, "+"), (-1, "-")):
                    value = base + sign * m * carrier
                    if value <= 0 or _value_exists(value, existing_values):
                        continue
                    suffix = "carrier_frequency" if m == 1 else f"{m}*carrier_frequency"
                    derived.append((f"{name}{sign_label}{suffix}", value, "derived_combination"))
                    existing_values.append(value)
    return derived


def _tighten_by_nearest_neighbor(
    rows: list[FrequencyReference],
    guard_ratio: float = 0.35,
    frequency_resolution_hz: float | None = None,
) -> list[FrequencyReference]:
    """B1 容差守卫: 每条参照的容差收紧到与最近邻参照间距的 guard_ratio 倍以内。

    防止相近家族互吞 —— 34/36 齿配置下 (fs−fc)=15.14 与 fp=14.30 仅差 0.84Hz,
    宽容差会把行星线误配到 sun (方案对比.md 已实证此误标)。

    邻近间距 < 频率分辨率时两参照物理上不可分, 此时容差保持在分辨率
    (峰定位精度下限) 并标 ``ambiguous_resolution``, 由 ``ambiguous_with``
    记录竞争标签 —— 而不是把两条参照都勒到匹配不上 (D4a)。
    """
    if len(rows) < 2:
        return rows
    floor = float(frequency_resolution_hz) if frequency_resolution_hz and frequency_resolution_hz > 0 else 0.0
    ordered = sorted(rows, key=lambda r: r.value_hz)
    out: list[FrequencyReference] = []
    for i, row in enumerate(ordered):
        gaps = []
        for j in (i - 1, i + 1):
            if 0 <= j < len(ordered):
                gap = abs(ordered[j].value_hz - row.value_hz)
                if gap > 1e-9:
                    gaps.append(gap)
        if not gaps:
            out.append(row)
            continue
        limit = min(gaps) * guard_ratio
        if row.tolerance_hz <= limit:
            out.append(row)
        elif limit < floor:
            out.append(FrequencyReference(row.name, row.value_hz, row.kind, floor, "ambiguous_resolution"))
        else:
            # 保留 ambiguous_resolution 告警语义 (分辨率不足是比邻近守卫更重要的数据质量信号)。
            quality = row.quality if row.quality == "ambiguous_resolution" else "neighbor_guarded"
            out.append(FrequencyReference(row.name, row.value_hz, row.kind, limit, quality))
    return out


def build_frequency_references(
    reference: Any,
    *,
    tolerance_percent: float = 2.5,
    frequency_resolution_hz: float | None = None,
    min_sideband_spacing_hz: float | None = None,
    sideband_guard_ratio: float = 0.45,
    center_tolerance_percent: float | None = None,
    distinguish_gmf_sidebands: bool = False,
    max_sideband_order: int = 4,
    sideband_reference_names: set[str] | None = None,
    speed_scale: float = 1.0,
    expand_harmonics: int = 5,
    include_combinations: bool = True,
) -> list[FrequencyReference]:
    """Build mesh, sideband-candidate, and optional GMF +/- k*spacing references.

    Historically matching used a single percentage tolerance for every
    reference. For planetary gearboxes this can merge the GMF center with its
    carrier sidebands. This builder gives every reference an absolute
    tolerance and can explicitly label mesh sidebands such as
    ``GMF+carrier_frequency``.

    B1/B2/B3 (PoC改进建议): ``expand_harmonics=K`` 对全部候选派生 2..K 次谐波族
    (含 fs 绝对转频), ``include_combinations`` 派生 ±{1,2}×carrier 组合音;
    ``distinguish_gmf_sidebands`` 的间距集合默认扩到全部候选 (含 LFCF);
    ``speed_scale`` 支持两遍转速精修 (所有理论值 × scale)。
    """
    if reference is None:
        return []
    scale = float(speed_scale) if speed_scale and speed_scale > 0 else 1.0
    min_spacing = min_sideband_spacing_hz or _min_sideband_spacing_hz(reference)
    if min_spacing:
        min_spacing = float(min_spacing) * scale
    rows: list[FrequencyReference] = []

    mesh = getattr(reference, "mesh_frequency", None)
    mesh_refs: list[tuple[str, float]] = []
    gmf = _positive_float(getattr(mesh, "value_hz", None))
    if gmf is not None:
        mesh_refs.append(("GMF", gmf * scale))
    for idx, harmonic_hz in enumerate(getattr(mesh, "harmonics_hz", []) or [], start=1):
        value = _positive_float(harmonic_hz)
        if value is not None:
            mesh_refs.append((f"GMF_{idx}x", value * scale))

    for name, value in mesh_refs:
        tol, quality = _reference_tolerance_hz(
            value,
            tolerance_percent=tolerance_percent,
            min_sideband_spacing_hz=min_spacing,
            sideband_guard_ratio=sideband_guard_ratio,
            center_tolerance_percent=center_tolerance_percent,
            frequency_resolution_hz=frequency_resolution_hz,
        )
        rows.append(FrequencyReference(name=name, value_hz=value, kind="mesh_center", tolerance_hz=tol, quality=quality))

    # Keep the original low-frequency sideband candidates as direct references.
    base_candidates = [(name, value * scale) for name, value in _sideband_spacing_candidates(reference)]
    spacing_rows: list[tuple[str, float, str]] = [(name, value, "sideband_candidate") for name, value in base_candidates]
    if int(expand_harmonics) > 1 or include_combinations:
        spacing_rows.extend(
            _derived_spacing_candidates(
                base_candidates,
                expand_harmonics=expand_harmonics,
                include_combinations=include_combinations,
            )
        )
    for name, value, kind in spacing_rows:
        tol, quality = _reference_tolerance_hz(
            value,
            tolerance_percent=tolerance_percent,
            min_sideband_spacing_hz=min_spacing,
            sideband_guard_ratio=0.0,
            center_tolerance_percent=None,
            frequency_resolution_hz=frequency_resolution_hz,
        )
        rows.append(FrequencyReference(name=name, value_hz=value, kind=kind, tolerance_hz=tol, quality=quality))

    if distinguish_gmf_sidebands and mesh_refs:
        # B2: 间距集合默认扩到全部基础候选 + sun_rotation_abs (此前仅 carrier,
        # GMF±(fs−fc)/±fs/±2fp 等成对边带无法命名)。
        if sideband_reference_names is not None:
            spacings = [(n, v) for n, v in base_candidates if n in sideband_reference_names]
        else:
            spacings = [(n, v) for n, v in base_candidates if n not in _NON_SPACING_REFERENCE_NAMES]
            sun_abs_row = next((r for r in spacing_rows if r[0] == "sun_rotation_abs"), None)
            if sun_abs_row is not None:
                spacings.append((sun_abs_row[0], sun_abs_row[1]))
        for mesh_name, mesh_value in mesh_refs:
            for spacing_name, spacing_hz in spacings:
                for order in range(1, max(1, int(max_sideband_order)) + 1):
                    for sign, sign_label in [(-1, "-"), (1, "+")]:
                        target = mesh_value + sign * order * spacing_hz
                        if target <= 0:
                            continue
                        suffix = spacing_name if order == 1 else f"{order}*{spacing_name}"
                        label = f"{mesh_name}{sign_label}{suffix}"
                        tol, quality = _reference_tolerance_hz(
                            target,
                            tolerance_percent=tolerance_percent,
                            min_sideband_spacing_hz=min_spacing,
                            sideband_guard_ratio=sideband_guard_ratio,
                            center_tolerance_percent=center_tolerance_percent,
                            frequency_resolution_hz=frequency_resolution_hz,
                        )
                        rows.append(
                            FrequencyReference(
                                name=label,
                                value_hz=target,
                                kind="mesh_sideband",
                                tolerance_hz=tol,
                                quality=quality,
                            )
                        )
    return _tighten_by_nearest_neighbor(rows, frequency_resolution_hz=frequency_resolution_hz)


def annotate_peaks_with_reference(
    peaks: list,
    reference: Any,
    tolerance_percent: float = 2.5,
    *,
    frequency_resolution_hz: float | None = None,
    min_sideband_spacing_hz: float | None = None,
    sideband_guard_ratio: float = 0.45,
    center_tolerance_percent: float | None = None,
    distinguish_gmf_sidebands: bool = False,
    max_sideband_order: int = 4,
    sideband_reference_names: set[str] | None = None,
    speed_scale: float = 1.0,
    expand_harmonics: int = 5,
    include_combinations: bool = True,
) -> int:
    """Best-effort: match peaks to theoretical references in-place.

    The default path remains compatible with older callers. Callers that need
    to distinguish GMF center peaks from GMF +/- carrier sidebands should pass
    ``distinguish_gmf_sidebands=True`` and a center tolerance cap.

    D4a (PoC改进建议): 同容差内存在第二候选参照时写 ``peak.ambiguous_with``,
    防止误标峰经跨带复现被"洗白"成稳定强证据 (方案对比.md 7.30Hz→planet 实为 3×carrier)。
    """
    if reference is None:
        return 0
    references = build_frequency_references(
        reference,
        tolerance_percent=tolerance_percent,
        frequency_resolution_hz=frequency_resolution_hz,
        min_sideband_spacing_hz=min_sideband_spacing_hz,
        sideband_guard_ratio=sideband_guard_ratio,
        center_tolerance_percent=center_tolerance_percent,
        distinguish_gmf_sidebands=distinguish_gmf_sidebands,
        max_sideband_order=max_sideband_order,
        sideband_reference_names=sideband_reference_names,
        speed_scale=speed_scale,
        expand_harmonics=expand_harmonics,
        include_combinations=include_combinations,
    )

    matched = 0
    for peak in peaks:
        candidates: list[tuple[float, float, FrequencyReference]] = []  # (norm_error, abs_error, ref)
        for ref in references:
            target_hz = ref.value_hz
            if target_hz <= 0.0 or ref.tolerance_hz <= 0.0:
                continue
            abs_error = abs(float(peak.x_value) - target_hz)
            if abs_error > ref.tolerance_hz:
                continue
            candidates.append((abs_error / ref.tolerance_hz, abs_error, ref))
        if not candidates:
            continue
        candidates.sort(key=lambda c: (c[0], c[1]))
        _, best_abs_error, best_ref = candidates[0]
        peak.matched_reference = best_ref.name
        peak.relative_error = best_abs_error / best_ref.value_hz if best_ref.value_hz > 0 else None
        peak.matched_reference_hz = best_ref.value_hz
        peak.matched_reference_kind = best_ref.kind
        peak.match_tolerance_hz = best_ref.tolerance_hz
        peak.match_quality = best_ref.quality
        # D4a: 记录同容差内的竞争标签及各自 rel_error (去掉同名, 最多 2 个)。
        ambiguous = []
        seen_names = {best_ref.name}
        for _, other_abs_error, other in candidates[1:]:
            if other.name in seen_names:
                continue
            seen_names.add(other.name)
            other_rel = other_abs_error / other.value_hz if other.value_hz > 0 else 0.0
            ambiguous.append(f"{other.name}(rel_err={other_rel:.4f})")
            if len(ambiguous) >= 2:
                break
        if hasattr(peak, "ambiguous_with"):
            peak.ambiguous_with = ambiguous or None
        matched += 1
    return matched


def estimate_speed_scale(
    peaks: list,
    *,
    min_matches: int = 3,
    min_abs_delta: float = 2e-4,
    max_abs_delta: float = 0.01,
) -> float | None:
    """B3: 从已匹配峰估计实际转速相对标称的比例因子 (两遍精修的第一遍产物)。

    取带符号相对误差 (x_value−ref)/ref 的中位数; 仅用 ref≥1Hz 的匹配以避免
    低频 bin 量化误差主导。|δ| 超出 [2e-4, 1%] 视为噪声或配置错误, 返回 None。
    """
    deltas: list[float] = []
    for peak in peaks:
        ref_hz = getattr(peak, "matched_reference_hz", None)
        kind = getattr(peak, "matched_reference_kind", None)
        if not ref_hz or float(ref_hz) < 1.0:
            continue
        if kind not in {"mesh_center", "mesh_sideband", "sideband_candidate", "derived_kinematic", "derived_family"}:
            continue
        try:
            x = float(peak.x_value)
        except (TypeError, ValueError):
            continue
        if x <= 0:
            continue
        deltas.append((x - float(ref_hz)) / float(ref_hz))
    if len(deltas) < min_matches:
        return None
    delta = float(np.median(deltas))
    if not (min_abs_delta <= abs(delta) <= max_abs_delta):
        return None
    return 1.0 + delta


def _clear_peak_matches(peaks: list) -> None:
    for peak in peaks:
        peak.matched_reference = None
        peak.relative_error = None
        peak.matched_reference_hz = None
        peak.matched_reference_kind = None
        peak.match_tolerance_hz = None
        peak.match_quality = None
        if hasattr(peak, "ambiguous_with"):
            peak.ambiguous_with = None


def annotate_with_speed_refinement(
    peaks: list,
    reference: Any,
    *,
    initial_speed_scale: float | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """B3 两遍转速精修匹配: (初值参照) annotate → 估残差 δ → scaled 参照重新 annotate。

    ``initial_speed_scale`` 来自 speed_refiner 写回 blackboard 的会话级 δ
    (缺省 1.0 = 名义转速)。返回 ``{"matched": n, "refined_speed_scale": s|None}``。
    残差无效 (匹配不足 / 超界) 时保留第一遍结果。旧 PoC 因 +0.12% 转速偏差把
    527.34Hz 判为"未解释能量"并自我怀疑转速偏 2% —— 本函数在匹配路径内消化该偏差。
    """
    base_scale = (
        float(initial_speed_scale)
        if isinstance(initial_speed_scale, (int, float)) and initial_speed_scale > 0
        else 1.0
    )
    matched = annotate_peaks_with_reference(peaks, reference, speed_scale=base_scale, **kwargs)
    residual = estimate_speed_scale(peaks)
    if residual is None:
        return {
            "matched": matched,
            "refined_speed_scale": round(base_scale, 6) if base_scale != 1.0 else None,
        }
    scale = base_scale * residual
    _clear_peak_matches(peaks)
    matched = annotate_peaks_with_reference(peaks, reference, speed_scale=scale, **kwargs)
    return {"matched": matched, "refined_speed_scale": round(scale, 6)}


def build_family_summary(
    freqs: Any,
    amps: Any,
    reference: Any,
    planet_count: int | None = None,
    *,
    speed_scale: float | None = None,
    max_harmonic: int = 5,
    floor_ratio: float = 5.0,
) -> list[dict[str, Any]]:
    """D1: 对每个 spacing 候选在全谱数组中搜谐波族, 输出族完整性与形态。

    shape 判据 (E1, 来自 ground truth 教训):
    - ``np_enhanced``: N_p 次成员幅值 ≥ 1.2×(2..N_p−1 次最大) → N_p 离散冲击
      (局部齿故障) 形态;
    - ``monotonic_decay``: 幅值非增 (容差 15%) → 强周期 AM 的失真谐波
      (几何偏差/偏心) 形态 —— 1200rpm 的 (fs−fc) 族 1.61/0.72/0.71/0.55 即此;
    - 其余 ``irregular`` / 单谐波 ``single``。

    修法二 (固定覆盖链问题分析 §5.1): 原判存门槛 "amp > floor_ratio × 全谱中位谱底"
    在低频段形同虚设 (实测超阈 100~1700 倍, 27/27 个族全部虚满 completeness=5)。收紧为:
    1. **局部谱底**: 谐波 target ±W 窗内 (W = min(20×df, 5×f0), 下限 5×df) 的中位幅值,
       判存要求 amp ≥ 局部谱底 × 10^(6/20) (≥6 dB 突出度);
    2. **可分辨性**: f0 < 3×df 的族标记 ``resolvability=unresolvable``, completeness 记 0
       (分辨率撑不起间距时"命中"只是 bin 撞车);
    3. **峰性**: 命中 bin 须为局部极大 (排除斜坡/平台上的采样点)。
    全谱中位谱底仍作为 ``amplitude_floor`` 字段保留 (E5 severity 用)。

    P1-1 fc-梳简并守卫 (故障诊断分析优化.md, sun1800 回归实证): 本配置
    Zr/Zp=106/36=2.944≈3 → f_pspin≈3×fc (偏差 1.9%), 3×df 容差下 fc 梳状谱
    (m×fc) 会整族伪装成 planet_local_fault 族 (completeness=5 + two_x_strong,
    E1 加成 0.88 → planet 反超真 sun 故障)。守卫: 非 carrier 族的命中峰若被
    m×fc 以更小相对误差解释 (且 fc 解释误差 <0.5%), 不计入该成员族 ——
    fc 梳是行星箱的默认解释 (Occam), 成员定位必须靠 fc 网格之外的唯一线。
    """
    if reference is None:
        return []
    f = np.asarray(freqs, dtype=float)
    a = np.asarray(amps, dtype=float)
    if f.size < 16 or a.size != f.size:
        return []
    positive = a[a > 0]
    if positive.size == 0:
        return []
    floor = float(np.median(positive))
    if floor <= 0:
        return []
    df = float(np.median(np.diff(f))) if f.size > 1 else 0.0
    scale = float(speed_scale) if speed_scale and speed_scale > 0 else 1.0
    prominence_ratio = 10.0 ** (6.0 / 20.0)  # 6 dB over local floor
    out: list[dict[str, Any]] = []
    bases = [
        (name, value)
        for name, value in _sideband_spacing_candidates(reference)
        if name not in _NON_SPACING_REFERENCE_NAMES
    ]
    # E7: fs 绝对转频 (sun_rotation_abs) 是几何偏差 (偏心/跳动/浮动太阳轮) 的
    # 一级指纹, 但它是派生参照不在基础候选里 —— 不补进来的话 fs 及倍频族在
    # family_summary 中不可见, E7 路由失去最强证据来源 (1200rpm 实证)。
    base_map = dict(bases)
    sun_rel = base_map.get("sun_relative_to_carrier")
    carrier = base_map.get("carrier_frequency")
    carrier_hz = float(carrier) * scale if carrier else None
    if sun_rel and carrier and not any(name == "sun_rotation_abs" for name, _ in bases):
        bases.append(("sun_rotation_abs", abs(sun_rel) + abs(carrier)))
    for name, base in bases:
        f0 = float(base) * scale
        if f0 <= 0 or f0 > f[-1]:
            continue
        if df > 0 and f0 < 3.0 * df:
            out.append(
                {
                    "name": name,
                    "spacing_hz": round(f0, 4),
                    "harmonics_found": [],
                    "amplitudes": [],
                    "family_completeness": 0,
                    "shape": "single",
                    "amplitude_floor": round(floor, 8),
                    "resolvability": "unresolvable",
                }
            )
            continue
        harmonics_found: list[int] = []
        amplitudes: list[float] = []
        for k in range(1, max_harmonic + 1):
            target = f0 * k
            if target > f[-1]:
                break
            tol = max(3.0 * df, 0.0025 * target)
            mask = (f >= target - tol) & (f <= target + tol)
            if not np.any(mask):
                continue
            idx_local = int(np.argmax(a[mask]))
            idx = int(np.nonzero(mask)[0][idx_local])
            amp = float(a[idx])
            # 峰性: 命中 bin 须为局部极大 (边界 bin 只查内侧邻居)。
            left_ok = idx == 0 or a[idx] >= a[idx - 1]
            right_ok = idx == a.size - 1 or a[idx] >= a[idx + 1]
            if not (left_ok and right_ok):
                continue
            # 局部谱底: target ±W 窗内中位幅值 (排除零幅 bin 的影响用整体窗中位即可)。
            half_w = max(5.0 * df, min(20.0 * df, 5.0 * f0)) if df > 0 else 0.0025 * target * 8
            wmask = (f >= target - half_w) & (f <= target + half_w)
            local_vals = a[wmask]
            local_floor = float(np.median(local_vals)) if local_vals.size else floor
            if local_floor <= 0:
                local_floor = floor
            if amp >= prominence_ratio * local_floor and amp > floor_ratio * floor:
                # P1-1 fc-梳简并守卫: 峰若被 m×fc 更精确解释 (fc 解释误差 <0.5% 且
                # 小于本族解释误差), 判为载波梳峰, 不计入非 carrier 成员族。
                if carrier_hz and carrier_hz > 0 and "carrier" not in name:
                    f_peak = float(f[idx])
                    m_fc = max(1, int(round(f_peak / carrier_hz)))
                    fc_err = abs(f_peak - m_fc * carrier_hz) / (m_fc * carrier_hz)
                    member_err = abs(f_peak - target) / target
                    if fc_err < 0.005 and fc_err <= member_err + 1e-12:
                        continue
                harmonics_found.append(k)
                amplitudes.append(amp)
        if not harmonics_found:
            continue
        out.append(
            {
                "name": name,
                "spacing_hz": round(f0, 4),
                "harmonics_found": harmonics_found,
                "amplitudes": [round(x, 6) for x in amplitudes],
                "family_completeness": len(harmonics_found),
                "shape": _classify_family_shape(harmonics_found, amplitudes, planet_count),
                # E5: 谱底 (中位幅值), 供 severity 的"族幅值相对谱底 dB 分档"。
                "amplitude_floor": round(floor, 8),
                "resolvability": "ok",
            }
        )
    return out


def _classify_family_shape(harmonics: list[int], amplitudes: list[float], planet_count: int | None) -> str:
    if len(harmonics) < 2:
        return "single"
    amp_by_k = dict(zip(harmonics, amplitudes))
    if planet_count and int(planet_count) >= 3 and int(planet_count) in amp_by_k:
        np_k = int(planet_count)
        mids = [amp_by_k[k] for k in range(2, np_k) if k in amp_by_k]
        if mids and amp_by_k[np_k] >= 1.2 * max(mids):
            return "np_enhanced"
    ordered = [amp_by_k[k] for k in sorted(amp_by_k)]
    if all(ordered[i + 1] <= ordered[i] * 1.15 for i in range(len(ordered) - 1)):
        return "monotonic_decay"
    return "irregular"


def summarize_reference_matches(peaks: list) -> dict[str, object]:
    """Group matched peaks by theoretical reference name.

    This separates "how many peak-table rows matched" from "how many
    independent reference frequencies were hit".
    """
    grouped: dict[str, list] = {}
    for peak in peaks:
        ref_name = getattr(peak, "matched_reference", None)
        if not ref_name:
            continue
        grouped.setdefault(str(ref_name), []).append(peak)

    rows: list[dict[str, object]] = []
    for ref_name, items in grouped.items():
        rel_errors = [
            float(getattr(p, "relative_error"))
            for p in items
            if getattr(p, "relative_error", None) is not None
        ]
        top = max(items, key=lambda p: p.amplitude)
        rows.append(
            {
                "reference": ref_name,
                "reference_kind": getattr(top, "matched_reference_kind", None),
                "reference_hz": getattr(top, "matched_reference_hz", None),
                "count": len(items),
                "top_peak_hz": float(top.x_value),
                "max_amplitude": float(max(p.amplitude for p in items)),
                "min_relative_error": min(rel_errors) if rel_errors else None,
                "min_match_tolerance_hz": min(
                    [
                        float(getattr(p, "match_tolerance_hz"))
                        for p in items
                        if getattr(p, "match_tolerance_hz", None) is not None
                    ],
                    default=None,
                ),
                "frequency_span_hz": [
                    float(min(p.x_value for p in items)),
                    float(max(p.x_value for p in items)),
                ],
            }
        )

    rows.sort(key=lambda r: float(r["max_amplitude"]), reverse=True)
    return {
        "matched_peak_count": sum(len(v) for v in grouped.values()),
        "unique_reference_count": len(grouped),
        "grouped_matches": rows,
    }


def build_plot_artifact(
    analysis_result: AnalysisResult,
    artifact_type: str,
    x_values: list[float],
    y_values: list[float],
    x_label: str,
    y_label: str,
    title: str,
    x_max: float | None = None,
    x_min: float | None = None,
) -> ArtifactRecord:
    """调用 dsp.artifacts.save_line_plot 保存 PNG，返回 ArtifactRecord。

    artifact 路径 = ``artifact_root / session_id / analysis_result_id / <type>.png``。
    ``x_max``/``x_min`` 只裁绘图范围 (谱类图的有效内容边界, 见 dsp.artifacts;
    倒谱类图用 x_min 跳过低倒频谱包络大幅值区)。
    """
    settings = get_settings()
    return save_line_plot(
        artifact_root=Path(settings.artifact_root),
        session_id=analysis_result.session_id,
        analysis_result_id=analysis_result.analysis_result_id,
        artifact_type=artifact_type,
        x_values=x_values,
        y_values=y_values,
        x_label=x_label,
        y_label=y_label,
        title=title,
        x_max=x_max,
        x_min=x_min,
    )


# M9: 诊断证据"质量"基线 —— 与"对假设的支持强度"(support_strength)解耦。
# 调用方未显式给 confidence_hint 时用此基线, 而非 fallback 到 support_strength
# (后者会让 calculate_support_score 出现 confidence×support = s² 的无语义平方)。
# M10 将把它按信号质量(SNR / 峰显著性 / 匹配度)动态化。
_DEFAULT_DIAGNOSTIC_CONFIDENCE = 0.85


def build_evidence(
    context: SkillExecutionContext,
    evidence_type: str,
    method: str,
    observed: dict[str, Any],
    support_hypothesis: str,
    support_strength: float,
    does_not_prove: list[str],
    limitations: list[str],
    recommended_next_questions: list[str],
    confidence_hint: float | None = None,
) -> EvidenceObject:
    """构造 EvidenceObject。

    强制要求：
    - ``does_not_prove`` 不能为空 —— 阶段 3 反 over-claim 硬约束；
    - ``limitations`` 至少 1 条；
    - ``support_strength`` ∈ [0, 1]：该证据对其主假设的**支持强度**；
    - ``confidence_hint`` ∈ [0, 1]：该证据**自身可信度/质量**（与支持强度正交）。

    M9 起 ``confidence_hint`` 与 ``support_strength`` 解耦：未显式给出时取诊断类质量基线
    ``_DEFAULT_DIAGNOSTIC_CONFIDENCE``，**不再** fallback 到 ``support_strength`` ——
    避免评分中 confidence × support = s² 的无语义双计。M10 将按信号质量动态化 confidence_hint。
    """
    conf = _DEFAULT_DIAGNOSTIC_CONFIDENCE if confidence_hint is None else max(0.0, min(1.0, float(confidence_hint)))
    return EvidenceObject(
        evidence_id=new_evidence_id(),
        session_id=context.session_id,
        evidence_type=evidence_type,
        method=method,
        confidence_hint=conf,
        observed=observed,
        supports=[EvidenceSupport(hypothesis=support_hypothesis, support_strength=support_strength)],
        does_not_prove=does_not_prove,
        limitations=limitations,
        recommended_next_questions=recommended_next_questions,
    )


def finalize_skill_result(
    output: dict[str, object],
    analysis_result: AnalysisResult,
    peak_table: PeakTable | None,
    artifacts: list[ArtifactRecord],
    evidences: list[EvidenceObject],
) -> SkillResult:
    """把所有产物打包成 SkillResult。

    自动同步 ``analysis_result.peak_table_id`` 与 ``peak_table.peak_table_id``，
    以及 ``analysis_result.artifact_ids``。
    """
    if peak_table is not None:
        analysis_result.peak_table_id = peak_table.peak_table_id
    analysis_result.artifact_ids = [artifact.artifact_id for artifact in artifacts]
    return SkillResult(
        output=output,
        analysis_result=analysis_result,
        peak_table=peak_table,
        artifacts=artifacts,
        evidences=evidences,
    )
