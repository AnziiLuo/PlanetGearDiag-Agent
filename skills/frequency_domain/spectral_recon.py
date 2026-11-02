"""skill ``spectral_recon``: 全频段能量侦察 (PoC改进建议 C4 + C5-lite)。

背景: kurtogram 选"冲击性最高"带 (稳态强线谱峭度低, 永不入选), 理论 GMF 带
max_freq 只覆盖低阶谐波 —— 600rpm 基准数据的全谱最强特征 1800.5/1810.3Hz 对
(7GMF±2fc, 次强峰 21 倍) 落在两条路径的盲区, 服务端与直接模式都漏看。

职责 (纯事实, 无评分):
1. 全 Nyquist 粗 PSD (0.5Hz 分辨率) → top-N 能量峰;
2. 每峰归类 l×GMF ± m×fc 网格 (内嵌转速精修 δ);
3. C5 双 tone 三条件判别: (a) 间距 ∈ k×fc/LFCF 网格 + (b) 中心 ∈ l×GMF 网格 +
   (c) 中心弱线 → ``mesh_sideband_pair_on_resonance`` (其包络"拍频"= 间距 =
   真实运动学 AM, 不是无关拍频); 三条件全不中 → ``unrelated_tone_pair``;
4. 未解释强能量 flag (≥3×已解释最强) → limitation, 驱动后续"能量主峰带"解调。
"""
from __future__ import annotations

import numpy as np

from dsp.peaks import detect_peaks
from dsp.spectral import welch_psd
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.evidence_builders.common import (
    build_analysis_result,
    build_evidence,
    build_plot_artifact,
    build_peak_table,
    finalize_skill_result,
    load_selected_signal,
)


def _grid_classify(freq: float, gmf: float, fc: float, *, max_m: int = 10, tol: float) -> tuple[int, int, float] | None:
    """freq → (l, m, residual_hz)；不落网格返回 None。"""
    if gmf <= 0 or fc <= 0 or freq < 0.5 * gmf:
        return None
    l = int(round(freq / gmf))
    if l < 1:
        return None
    m_float = (freq - l * gmf) / fc
    m = int(round(m_float))
    if abs(m) > max_m:
        return None
    residual = abs(freq - (l * gmf + m * fc))
    if residual > tol:
        return None
    return l, m, residual


def classify_tone_pairs(
    strongest: list,
    freqs: np.ndarray,
    amps: np.ndarray,
    *,
    gmf_s: float,
    fc_s: float,
    bin_hz: float,
    lfcf_spacings: list[float],
) -> list[dict]:
    """C5 完整版: 双 tone 三条件判别 (强峰两两配对, 仅限"像一对"的组合:
    幅值可比 ≤5× 且间距 ≤8×fc)。

    (a) 间距 ∈ k×fc 或 LFCF 网格; (b) 中心 ∈ l×GMF 网格 (精修转速);
    (c) 中心处存在弱线 (I&K m=0 抑制下可为弱峰)。
    三者全中 → mesh_sideband_pair_on_resonance (包络"拍频"=间距=真实运动学 AM);
    全不中 → unrelated_tone_pair (拍频为伪调制); 部分命中 → partial_grid_match。
    防两类相反误读: 把啮合边带对当无关共振 (方案对比.md 1800Hz 对), 或把真拍频当故障调制。
    """
    tone_pairs: list[dict] = []
    if fc_s <= 0 or gmf_s <= 0:
        return tone_pairs
    for i in range(len(strongest)):
        for j in range(i + 1, len(strongest)):
            f1, f2 = sorted((float(strongest[i].x_value), float(strongest[j].x_value)))
            a1, a2 = float(strongest[i].amplitude), float(strongest[j].amplitude)
            spacing = f2 - f1
            if spacing <= 0 or spacing > 8.0 * fc_s:
                continue
            if max(a1, a2) > 5.0 * max(min(a1, a2), 1e-12):
                continue
            # (a) 间距 ∈ k×fc (k=1..6) 或 k×LFCF (k=1..3)
            spacing_hit = None
            k_fc = int(round(spacing / fc_s))
            if 1 <= k_fc <= 6 and abs(spacing - k_fc * fc_s) <= max(2 * bin_hz, 0.1 * fc_s):
                spacing_hit = f"{k_fc}xfc"
            else:
                for lf in lfcf_spacings:
                    k_lf = int(round(spacing / lf)) if lf > 0 else 0
                    if 1 <= k_lf <= 3 and abs(spacing - k_lf * lf) <= max(2 * bin_hz, 0.05 * lf):
                        spacing_hit = f"{k_lf}x{lf:.3f}Hz"
                        break
            # (b) 中心 ∈ l×GMF
            center = (f1 + f2) / 2.0
            l = int(round(center / gmf_s))
            center_hit = bool(l >= 1 and abs(center - l * gmf_s) <= max(2 * bin_hz, 0.3 * fc_s))
            # (c) 中心处弱线: 中心 ±max(2bin, 0.05fc) 内幅值 ≥ 5×局部谱底 (中心 ±2fc 窗中位)
            center_line = False
            win = (freqs >= center - 2.0 * fc_s) & (freqs <= center + 2.0 * fc_s)
            if np.any(win):
                local_floor = float(np.median(amps[win]))
                near = (freqs >= center - max(2 * bin_hz, 0.05 * fc_s)) & (
                    freqs <= center + max(2 * bin_hz, 0.05 * fc_s)
                )
                if local_floor > 0 and np.any(near):
                    center_line = bool(float(np.max(amps[near])) >= 5.0 * local_floor)
            hits = [spacing_hit is not None, center_hit, center_line]
            if all(hits):
                label = "mesh_sideband_pair_on_resonance"
            elif not any(hits):
                label = "unrelated_tone_pair"
            else:
                label = "partial_grid_match"
            tone_pairs.append(
                {
                    "pair_hz": [round(f1, 4), round(f2, 4)],
                    "spacing_hz": round(spacing, 4),
                    "spacing_match": spacing_hit,
                    "center_on_gmf_grid": center_hit,
                    "center_l_gmf": l if center_hit else None,
                    "center_line_present": center_line,
                    "label": label,
                }
            )
    return tone_pairs


class SpectralReconSkill(BaseSkill):
    action_card = SkillActionCard(
        name="spectral_recon",
        description="Full-Nyquist spectral reconnaissance: top energy peaks classified on the l*GMF±m*fc grid, mesh-sideband tone-pair detection, unexplained-energy flag.",
        diagnostic_intents=["survey_full_spectrum_energy"],
        evidence_targets=["spectral_recon_summary"],
        required_inputs=["signal_selection"],
        outputs=["recon"],
        does_not_prove=["fault_location", "fault_severity"],
    )

    def run(self, context: SkillExecutionContext, parameters: dict[str, object]):
        signal, data, selection = load_selected_signal(context, parameters)
        fs = float(signal.sampling_rate_hz)
        target_res = float(parameters.get("target_resolution_hz", 0.5))
        nperseg = min(len(data), max(1024, int(fs / max(target_res, 0.05))))
        spectrum = welch_psd(data, fs, nperseg=nperseg, overlap=0.5, max_freq_hz=None)
        freqs = np.asarray(spectrum.x_values, dtype=float)
        amps = np.asarray(spectrum.y_values, dtype=float)
        bin_hz = float(freqs[1] - freqs[0]) if freqs.size > 1 else target_res

        peaks = detect_peaks(spectrum.x_values, spectrum.y_values, self.action_card.name, float(np.max(amps)) * 0.002 if amps.size else 0.0)
        peaks = sorted(peaks, key=lambda p: -p.amplitude)[: int(parameters.get("top_n", 20))]

        gmf = None
        fc = None
        try:
            reference = context.repositories["theoretical_reference_repository"].get_by_session(context.session_id)
            gmf = float(reference.mesh_frequency.value_hz)
            carrier = next(
                (float(c.value_hz) for c in reference.sideband_candidates if c.name == "carrier_frequency"),
                None,
            )
            fc = carrier
        except Exception:
            reference = None

        classified: list[dict] = []
        unclassified: list[dict] = []
        refined_speed_scale = None
        if gmf and fc:
            tol = max(bin_hz, 0.3 * fc)
            # 第一遍: 名义网格, 从最强 5 峰估 δ (B3 同型两遍精修)。
            scales: list[float] = []
            for p in peaks[:5]:
                hit = _grid_classify(float(p.x_value), gmf, fc, tol=tol)
                if hit is None:
                    continue
                l, m, _ = hit
                nominal = l * gmf + m * fc
                if nominal > 0:
                    scales.append(float(p.x_value) / nominal)
            scale = float(np.median(scales)) if len(scales) >= 3 else 1.0
            if 2e-4 <= abs(scale - 1.0) <= 0.01:
                refined_speed_scale = round(scale, 6)
            else:
                scale = 1.0
            gmf_s, fc_s = gmf * scale, fc * scale
            tol = max(bin_hz, 0.3 * fc_s)
            for p in peaks:
                hit = _grid_classify(float(p.x_value), gmf_s, fc_s, tol=tol)
                entry = {"frequency_hz": round(float(p.x_value), 4), "amplitude": float(p.amplitude)}
                if hit is None:
                    unclassified.append(entry)
                else:
                    l, m, residual = hit
                    entry.update({"l": l, "m": m, "residual_hz": round(residual, 4), "label": f"{l}xGMF{m:+d}fc"})
                    classified.append(entry)
            # C5 完整版: 双 tone 三条件判别 (top-6 配对, 见 classify_tone_pairs)。
            lfcf_spacings = [
                float(c.value_hz)
                for c in (getattr(reference, "sideband_candidates", None) or [])
                if getattr(c, "value_hz", None) and float(c.value_hz) > 0 and "hunting" not in str(c.name)
            ]
            tone_pairs = classify_tone_pairs(
                peaks[:6],
                freqs,
                amps,
                gmf_s=gmf_s,
                fc_s=fc_s,
                bin_hz=bin_hz,
                lfcf_spacings=lfcf_spacings,
            )
        else:
            unclassified = [
                {"frequency_hz": round(float(p.x_value), 4), "amplitude": float(p.amplitude)} for p in peaks
            ]
            tone_pairs = []

        max_classified = max((e["amplitude"] for e in classified), default=0.0)
        max_unclassified = max((e["amplitude"] for e in unclassified), default=0.0)
        unexplained_energy_flag = bool(max_classified > 0 and max_unclassified >= 3.0 * max_classified)

        observed = {
            "nperseg": nperseg,
            "frequency_resolution_hz": bin_hz,
            "max_freq_hz": float(freqs[-1]) if freqs.size else None,
            "refined_speed_scale": refined_speed_scale,
            "classified_peaks": classified,
            "unclassified_peaks": unclassified,
            "tone_pairs": tone_pairs,
            "unexplained_energy_flag": unexplained_energy_flag,
        }
        limitations = [
            "Reconnaissance-level resolution (~0.5 Hz); fine sideband work needs the high-resolution matcher.",
            "Grid classification assumes the theoretical reference (GMF/fc) is available and speed is near nominal.",
        ]
        if unexplained_energy_flag:
            limitations.append(
                "Strong spectral energy is NOT explained by the l*GMF±m*fc grid; demodulate an energy-peak band before concluding."
            )
        analysis = build_analysis_result(
            context,
            signal,
            selection,
            self.action_card.name,
            str(parameters.get("diagnostic_question", "Full-spectrum energy reconnaissance")),
            observed,
        )
        peak_table = build_peak_table(analysis, "hz", peaks)
        artifact = build_plot_artifact(
            analysis, "spectral_recon", spectrum.x_values, spectrum.y_values, "Hz", "PSD", "Spectral Recon (full Nyquist)"
        )
        evidence = build_evidence(
            context,
            "spectral_recon_summary",
            self.action_card.name,
            observed,
            "spectral_recon_completed",
            0.3,
            self.action_card.does_not_prove,
            limitations,
            ["Which GMF harmonic region carries the strongest sideband energy, and is it covered by an envelope band?"],
        )
        # 修法 E (LLM可见性缺口分析): 全 Nyquist PSD 进 output → 自动 offload,
        # 供 inspect_spectrum 在任意频段确定性重提峰。
        return finalize_skill_result(
            {
                "recon": observed,
                "spectrum": {"x_values": list(spectrum.x_values), "y_values": list(spectrum.y_values)},
            },
            analysis,
            peak_table,
            [artifact],
            [evidence],
        )
