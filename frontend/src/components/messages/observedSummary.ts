/**
 * observation_compact.observed → 人类可读摘要行 + 数据行 (P2-1, 前端修改建议 §五).
 *
 * 与后端 `_compact_observed_by_method` 的字段约定一一对应; 未注册 method 走通用标量拼接。
 * 返回 null 表示没有可摘要的内容 (卡片不渲染摘要层)。
 */

type Obs = Record<string, unknown>;

export interface ObservedSummary {
  /** 结论式摘要句 (卡片正文, 加粗层) */
  summary: string;
  /** 关键数值单行 (mono 数据层), 可为空 */
  dataLine: string;
}

const num = (v: unknown, digits = 4): string =>
  typeof v === "number" ? v.toFixed(digits).replace(/\.?0+$/, "") : "—";

function rows(obs: Obs, key: string): Obs[] {
  const v = obs[key];
  return Array.isArray(v) ? (v.filter((x) => typeof x === "object" && x != null) as Obs[]) : [];
}

export function summarizeObserved(method: string, obs: Obs, language: "zh" | "en" = "zh"): ObservedSummary | null {
  try {
    switch (method) {
      case "spectral_recon": {
        const classified = rows(obs, "classified_peaks").length;
        const unclassified = rows(obs, "unclassified_peaks").length;
        return {
          summary: language === "en" ? `Full-spectrum survey: ${classified} of the top ${classified + unclassified} peaks fit the l×GMF±m×fc grid; ${obs["unexplained_energy_flag"] ? "strong unexplained energy remains" : "no strong unexplained energy"}.` : `全谱侦察：top-${classified + unclassified} 峰中 ${classified} 个可归入 l×GMF±m×fc 网格${
            obs["unexplained_energy_flag"] ? "，⚠ 存在未解释强能量" : "，无未解释强能量"
          }。`,
          dataLine: `Δf=${num(obs["frequency_resolution_hz"])}Hz · ${language === "en" ? "δ estimate" : "δ粗估"}=${num(obs["refined_speed_scale"], 6)}`,
        };
      }
      case "speed_refiner":
        return {
          summary: language === "en" ? `Speed refinement: δ = ${num(obs["delta_percent"])}% (quality=${obs["quality"]}); subsequent theory references use the refined value.` : `转速精修：δ = ${num(obs["delta_percent"])}%（quality=${obs["quality"]}），后续理论参照按精修值生成。`,
          dataLine: `refined_scale=${num(obs["refined_speed_scale"], 6)} · GMF=${num(obs["gmf_hz"], 2)}Hz`,
        };
      case "fast_kurtogram": {
        const band = (obs["recommended_band"] ?? {}) as Obs;
        return {
          summary: language === "en" ? `Kurtogram band selection: optimal resonance band ${num(obs["best_band_low_hz"], 2)}–${num(obs["best_band_high_hz"], 2)} Hz.` : `Kurtogram 选带：最优共振带 ${num(obs["best_band_low_hz"], 2)}–${num(obs["best_band_high_hz"], 2)} Hz。`,
          dataLine: `score=${num(obs["best_score"], 3)} · conf=${num(band["confidence"], 2)}`,
        };
      }
      case "envelope_spectrum": {
        const peaks = rows(obs, "top_peaks");
        const top = peaks
          .slice(0, 3)
          .map((p) => `${num(p["x_value"], 3)}Hz→${p["matched_reference"] ?? "—"}`)
          .join(", ");
        const band = obs["selected_band"];
        const bandStr = Array.isArray(band) && band.length === 2 ? `${num(band[0], 2)}–${num(band[1], 2)}Hz` : "?";
        return {
          summary: language === "en" ? `Envelope spectrum [${bandStr}]: ${obs["matched_reference_count"] ?? 0}/${peaks.length} peaks match theory references.` : `包络谱 [${bandStr}]：${obs["matched_reference_count"] ?? 0}/${peaks.length} 峰匹配理论参照。`,
          dataLine: `top: ${top || "—"} · src=${obs["band_source"] ?? "?"}`,
        };
      }
      case "peak_to_theory_matcher": {
        const grouped = rows(obs, "grouped_matches");
        const strongest = grouped.reduce<Obs | null>(
          (best, g) => (best == null || Number(g["max_amplitude"] ?? 0) > Number(best["max_amplitude"] ?? 0) ? g : best),
          null,
        );
        return {
          summary: language === "en" ? `Peak-to-theory matching: ${obs["matched_count"]} measured peaks match ${obs["unique_reference_count"]} distinct theory references.` : `理论峰匹配：${obs["matched_count"]} 个实测峰命中 ${obs["unique_reference_count"]} 个不同理论参照。`,
          dataLine: strongest
            ? `${language === "en" ? "strongest" : "最强"} ${num(strongest["top_peak_hz"], 3)}Hz→${strongest["reference"]} (amp=${num(strongest["max_amplitude"], 2)})`
            : "",
        };
      }
      case "gmf_sideband_detector": {
        const spacing = rows(obs, "per_spacing")
          .sort((a, b) => Number(b["combined_score"] ?? 0) - Number(a["combined_score"] ?? 0))
          .slice(0, 5)
          .map((r) => `${r["spacing_name"]}:${num(r["combined_score"], 2)}`)
          .join(" | ");
        return {
          summary: language === "en" ? `GMF sideband scan: best spacing = ${obs["best_spacing_name"] ?? "—"} (see quantitative comparison below).` : `GMF 边带扫描：最佳间距 = ${obs["best_spacing_name"] ?? "—"}（多间距定量对比见数据行）。`,
          dataLine: `per_spacing ${spacing}`,
        };
      }
      case "sideband_rule_checker": {
        const tv = rows(obs, "top_violations")[0];
        return {
          summary: `${language === "en" ? "I&K phasing rule: violation energy ratio" : "I&K 相位规则：违规能量比"} ${num(obs["violation_energy_ratio"], 2)}（${obs["classified_line_count"]} ${language === "en" ? "lines" : "线"}，phasing=${obs["phasing_type"]}）${
            Number(obs["violation_energy_ratio"] ?? 0) >= 0.25 ? (language === "en" ? " — planetary symmetry is broken" : "—— 行星系对称性被破坏") : ""
          }。`,
          dataLine: tv ? `${language === "en" ? "top violation" : "top违规"} ${num(tv["frequency_hz"], 2)}Hz (l=${tv["l"]}, m=${tv["m"]})` : "",
        };
      }
      default: {
        // 通用: 前 4 个标量字段
        const bits: string[] = [];
        for (const [k, v] of Object.entries(obs)) {
          if (typeof v === "number" || typeof v === "boolean" || (typeof v === "string" && v.length <= 24)) {
            bits.push(`${k}=${typeof v === "number" ? num(v) : v}`);
          }
          if (bits.length >= 4) break;
        }
        return bits.length ? { summary: "", dataLine: bits.join(" · ") } : null;
      }
    }
  } catch {
    return null;
  }
}
