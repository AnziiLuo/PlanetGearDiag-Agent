/**
 * 频谱观测面板 — 冷色仪器面板 (前端修改建议.md §四 定稿: 浅蓝灰底, 非深色).
 *
 * 数据: /api/spectra (offload npz 裁剪降采样) + /api/context reference (理论网格).
 * 交互: 选中假设 → 叠加其"预言谱线族" (GMF ± m×特征间距), 命中✓橙实线 / 未命中灰虚线.
 * 命中判定: 预言频率 ±max(3×分辨率, 0.15Hz) 窗内幅值 ≥ 6× 窗口中位幅值.
 * 违规边带 (I&K) 标注属 P2 (需齿数, 见文档 §4.4).
 */
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useLanguage } from "@/i18n";
import {
  getReference,
  listSessionSpectra,
  readSpectrum,
  type TheoreticalReference,
} from "@/api/spectra";
import { getSession } from "@/api/sessions";
import { getAsset } from "@/api/assets";
import { listEvidence } from "@/api/evidence";

/** 假设 → 预言边带间距的候选名匹配串 (对 reference.sideband_candidates.name 做子串匹配). */
const OVERLAY_RULES: Record<string, { label: string; labelEn: string; needles: string[] }> = {
  planet_gear_local_fault: {
    label: "planet_local — GMF ± m×行星故障特征间距",
    labelEn: "planet_local — GMF ± m×planet fault spacing",
    needles: ["planet_local", "planet_spin"],
  },
  sun_gear_local_fault: {
    label: "sun_local — GMF ± m×太阳轮故障特征间距",
    labelEn: "sun_local — GMF ± m×sun fault spacing",
    needles: ["sun_local", "sun_relative"],
  },
  ring_gear_local_fault: {
    label: "ring/planet_pass — GMF ± m×行星通过频率",
    labelEn: "ring/planet_pass — GMF ± m×planet pass frequency",
    needles: ["ring_local", "planet_pass"],
  },
  input_shaft_or_sun_geometric_deviation: {
    label: "geo_deviation — GMF ± m×载架频率 (1阶强快衰减形态)",
    labelEn: "geo_deviation — GMF ± m×carrier frequency (rapid first-order decay)",
    needles: ["carrier"],
  },
  carrier_modulation_only: {
    label: "carrier_modulation — GMF ± m×载架频率",
    labelEn: "carrier_modulation — GMF ± m×carrier frequency",
    needles: ["carrier"],
  },
  planet_load_sharing_inequality: {
    label: "load_sharing — GMF ± m×载架频率 (违反顺序相位对称)",
    labelEn: "load_sharing — GMF ± m×carrier frequency (phasing asymmetry)",
    needles: ["carrier"],
  },
  planet_bearing_fault: {
    label: "planet_bearing — 轴承特征频率族",
    labelEn: "planet_bearing — bearing characteristic frequencies",
    needles: ["bpfo", "bpfi", "bsf", "ftf"],
  },
};

const W = 420;
const H = 200;
const PB = 22; // x 轴刻度带高

interface Props {
  sessionId: string | null;
  streaming: boolean;
  selectedHypothesis: string | null;
}

export function SpectrumPanel({ sessionId, streaming, selectedHypothesis }: Props) {
  const { language, t } = useLanguage();
  const sources = useQuery({
    queryKey: ["spectra-list", sessionId],
    queryFn: () => listSessionSpectra(sessionId as string),
    enabled: sessionId != null,
    refetchInterval: (q) =>
      streaming ? 8000 : (q.state.data?.length ?? 0) > 0 ? false : 10000,
  });
  const reference = useQuery({
    queryKey: ["reference", sessionId],
    queryFn: () => getReference(sessionId as string),
    enabled: sessionId != null,
    retry: false, // 参照未构建时 404, 不重试
    // 参照由核心链首次调 matcher 时自动构建 —— 拿到前低频轮询
    refetchInterval: (q) => (q.state.data ? false : 10000),
  });

  const gmf = reference.data?.mesh_frequency?.value_hz ?? null;
  const fc =
    reference.data?.sideband_candidates?.find((s) => s.name.includes("carrier"))
      ?.value_hz ?? null;
  // l×GMF 中心切换: 后端 gmf_sideband_detector 本就多中心扫描 (B4, 故障边带主要住在
  // 高阶 GMF 区), 前端提供 1×..N× 观察入口, 叠加线族 = l×GMF ± m×特征间距
  const [centerL, setCenterL] = useState(1);
  const harmonicCount = Math.max(
    1,
    Math.min(reference.data?.mesh_frequency?.harmonics_hz?.length ?? 1, 5),
  );
  const center = gmf != null ? gmf * centerL : null;
  const overlay = useMemo(() => {
    if (!selectedHypothesis || center == null || !reference.data) return null;
    return buildOverlay(selectedHypothesis, center, reference.data);
  }, [selectedHypothesis, center, reference.data]);

  // 窗口: 默认 center ±6.5×fc; 选中假设时动态扩窗覆盖其预言谱线族 ——
  // 否则 sun_local(60.57Hz) 等大间距边带天生落在窗外, 会被误读成"没被计算"。
  const halfSpan = useMemo(() => {
    if (center == null || fc == null) return null;
    const base = 6.5 * fc;
    if (!overlay) return base;
    const maxOffset = Math.max(0, ...overlay.lines.map((l) => Math.abs(l - center)));
    return Math.max(base, maxOffset * 1.12);
  }, [center, fc, overlay]);
  const xMin = center != null && halfSpan != null ? Math.max(0, center - halfSpan) : 0;
  const xMax = center != null && halfSpan != null ? center + halfSpan : 200;

  const best = sources.data?.[0] ?? null;
  const slice = useQuery({
    queryKey: ["spectrum", best?.tool_call_id, Math.round(xMin), Math.round(xMax)],
    queryFn: () =>
      readSpectrum(best!.tool_call_id, { x_min_hz: xMin, x_max_hz: xMax, max_points: 1200 }),
    enabled: best != null,
  });

  // P2-3: 违规边带 (I&K) —— session→asset 两跳拿 Zr/N; δ 从 speed_refiner evidence
  const session = useQuery({
    queryKey: ["session", sessionId],
    queryFn: () => getSession(sessionId as string),
    enabled: sessionId != null,
  });
  const asset = useQuery({
    queryKey: ["asset", session.data?.asset_id],
    queryFn: () => getAsset(session.data!.asset_id),
    enabled: session.data?.asset_id != null,
  });
  const evidence = useQuery({
    queryKey: ["evidence", sessionId],
    queryFn: () => listEvidence(sessionId as string),
    enabled: sessionId != null,
    staleTime: 30_000,
  });
  const ringTeeth = asset.data?.gear_config?.ring_teeth ?? null;
  const planetCount = asset.data?.gear_config?.planet_count ?? null;
  const delta = useMemo(() => {
    const sr = evidence.data?.find((e) => e.method === "speed_refiner");
    const v = sr?.observed?.["refined_speed_scale"];
    return typeof v === "number" && v > 0 ? v : 1.0;
  }, [evidence.data]);
  const ikParams =
    gmf != null && fc != null && ringTeeth != null && planetCount != null && planetCount >= 2
      ? { gmf: gmf * delta, fc: fc * delta, ringTeeth, planetCount }
      : null;

  const hasData = slice.data != null && slice.data.frequencies.length > 1;

  return (
    <div className="border border-instrument-border bg-instrument p-3.5 pb-2.5 shadow-card">
      <h2 className="font-display text-[13px] font-semibold text-ink border-b border-instrument-line pb-1.5 mb-2 flex items-baseline gap-2">
        {t("频谱观测")}
        <span className="font-mono text-[9px] tracking-caps uppercase text-ink-400 font-semibold">
          instrument{best ? ` · ${best.skill}` : ""}
        </span>
      </h2>
      <div className="text-[11px] text-ink-400 mb-1.5 flex items-baseline gap-2 flex-wrap">
        <span>
          {sessionId == null || !hasData
            ? (language === "en" ? "Standby — the measured spectrum near GMF appears after diagnosis starts" : "待命 — 诊断启动后此处显示 GMF 邻域实测谱")
            : overlay
              ? (
                <>
                  {language === "en" ? "Overlay:" : "当前叠加:"} <b className="text-ink font-medium">{language === "en" ? OVERLAY_RULES[selectedHypothesis ?? ""]?.labelEn ?? overlay.label : overlay.label}</b>
                </>
              )
              : (language === "en" ? "Select a hypothesis above to overlay its predicted spectral lines" : "点击上方假设可叠加其预言谱线族")}
        </span>
        {hasData && gmf != null && harmonicCount > 1 && (
          <span className="ml-auto flex items-center gap-1 shrink-0">
            <span className="font-mono text-[9px] tracking-caps uppercase">{language === "en" ? "Center" : "中心"}</span>
            {Array.from({ length: harmonicCount }, (_, i) => i + 1).map((l) => (
              <button
                key={l}
                onClick={() => setCenterL(l)}
                className={`font-mono text-[10px] px-1.5 py-px border transition ${
                  centerL === l
                    ? "border-agent text-agent bg-agent/[.06]"
                    : "border-instrument-line text-ink-400 hover:text-ink hover:border-ink-300"
                }`}
                title={language === "en" ? `Inspect sidebands around ${l}×GMF (${(gmf * l).toFixed(1)} Hz)` : `观察 ${l}×GMF (${(gmf * l).toFixed(1)} Hz) 邻域的边带族`}
              >
                {l}×
              </button>
            ))}
          </span>
        )}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="bg-instrument-plot border border-instrument-line">
        {hasData && center != null ? (
          <SpectrumChart
            freqs={slice.data!.frequencies}
            amps={slice.data!.amplitudes}
            xMin={xMin}
            xMax={xMax}
            resolution={slice.data!.frequency_resolution_hz}
            overlay={overlay}
            ik={ikParams}
          />
        ) : (
          <IdleChart />
        )}
      </svg>
      <SpecNotes gmf={gmf} reference={reference.data ?? null} showViolation={ikParams != null} />
    </div>
  );
}

// ---------------------------------------------------------------------------

interface OverlayLines {
  label: string;
  lines: number[];
}

function buildOverlay(
  hypName: string,
  gmf: number,
  ref: TheoreticalReference,
): OverlayLines | null {
  const rule = OVERLAY_RULES[hypName];
  if (!rule) return null;
  const spacings = (ref.sideband_candidates ?? [])
    .filter((c) => rule.needles.some((n) => c.name.toLowerCase().includes(n)))
    .map((c) => c.value_hz)
    .filter((v) => v > 0);
  if (spacings.length === 0) return null;
  const lines = new Set<number>([gmf]);
  for (const s of spacings) {
    for (let m = 1; m <= 3; m++) {
      lines.add(gmf + m * s);
      lines.add(gmf - m * s);
    }
  }
  return { label: rule.label, lines: [...lines].sort((a, b) => a - b) };
}

interface IKParams {
  gmf: number;
  fc: number;
  ringTeeth: number;
  planetCount: number;
}

function SpectrumChart({
  freqs,
  amps,
  xMin,
  xMax,
  resolution,
  overlay,
  ik,
}: {
  freqs: number[];
  amps: number[];
  xMin: number;
  xMax: number;
  resolution: number;
  overlay: OverlayLines | null;
  ik: IKParams | null;
}) {
  const { language } = useLanguage();
  const fx = (f: number) => ((f - xMin) / (xMax - xMin)) * (W - 8) + 4;
  const maxAmp = Math.max(...amps, 1e-12);
  // sqrt 标度: 弱边带在线性标度下不可见
  const ay = (a: number) => H - PB - Math.sqrt(Math.max(a, 0) / maxAmp) * (H - PB - 14);

  const path = freqs.map((f, i) => `${i === 0 ? "M" : "L"}${fx(f).toFixed(1)},${ay(amps[i]).toFixed(1)}`).join(" ");

  // 命中判定的辅助: 窗内中位幅值
  const sorted = [...amps].sort((a, b) => a - b);
  const median = sorted[Math.floor(sorted.length / 2)] || 1e-12;
  const tol = Math.max(3 * resolution, 0.15);
  const isHit = (line: number) => {
    let best = 0;
    for (let i = 0; i < freqs.length; i++) {
      if (Math.abs(freqs[i] - line) <= tol) best = Math.max(best, amps[i]);
    }
    return best >= 6 * median;
  };

  // P2-3: 客户端提峰 (局部极大 + ≥6×中位) → I&K 判定 (l·Zr+m) mod N ≠ 0 → 违规琥珀点
  const violations = useMemo(() => {
    if (!ik) return [];
    const out: { f: number; a: number }[] = [];
    const residualTol = Math.max(3 * resolution, 0.15 * ik.fc);
    for (let i = 1; i < freqs.length - 1; i++) {
      const a = amps[i];
      if (a < 6 * median || a <= amps[i - 1] || a < amps[i + 1]) continue;
      const f = freqs[i];
      const l = Math.round(f / ik.gmf);
      if (l < 1) continue;
      const m = Math.round((f - l * ik.gmf) / ik.fc);
      const residual = Math.abs(f - (l * ik.gmf + m * ik.fc));
      if (residual > residualTol) continue;
      if ((l * ik.ringTeeth + m) % ik.planetCount !== 0) out.push({ f, a });
    }
    return out.sort((p, q) => q.a - p.a).slice(0, 8);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [freqs, amps, ik, resolution, median]);

  const gridStep = Math.max(5, Math.round((xMax - xMin) / 10 / 5) * 5);
  const gridStart = Math.ceil(xMin / gridStep) * gridStep;
  const grids: number[] = [];
  for (let f = gridStart; f <= xMax; f += gridStep) grids.push(f);

  return (
    <>
      {grids.map((f) => (
        <g key={`g-${f}`}>
          <line x1={fx(f)} y1={10} x2={fx(f)} y2={H - PB} stroke="#DCE3EB" strokeWidth={0.7} />
          <text x={fx(f)} y={H - 8} fill="#8A93A8" fontSize={8} textAnchor="middle" className="font-mono">
            {f}
          </text>
        </g>
      ))}
      {overlay?.lines
        .filter((f) => f >= xMin && f <= xMax)
        .map((f) => {
          const hit = isHit(f);
          return (
            <g key={`o-${f.toFixed(3)}`}>
              <line
                x1={fx(f)}
                y1={10}
                x2={fx(f)}
                y2={H - PB}
                stroke={hit ? "#D9531E" : "#8A93A8"}
                strokeWidth={hit ? 1.6 : 1}
                strokeDasharray={hit ? undefined : "3 3"}
                opacity={hit ? 0.95 : 0.7}
              />
              {hit && (
                <text x={fx(f)} y={9} fill="#D9531E" fontSize={6.5} textAnchor="middle">
                  ✓
                </text>
              )}
            </g>
          );
        })}
      <path d={path} fill="none" stroke="#1B2845" strokeWidth={1.1} />
      {violations.map((v) => (
        <circle
          key={`v-${v.f.toFixed(3)}`}
          cx={fx(v.f)}
          cy={ay(v.a) - 4}
          r={2.2}
          fill="#B8860B"
        >
          <title>{language === "en" ? `Violating sideband ${v.f.toFixed(3)} Hz (expected suppression by I&K phasing)` : `违规边带 ${v.f.toFixed(3)} Hz (I&K 相位规则应抑制)`}</title>
        </circle>
      ))}
      <text x={6} y={16} fill="#4A5878" fontSize={8} className="font-mono">
        PSD · {xMin.toFixed(0)}–{xMax.toFixed(0)} Hz · Δf={resolution.toFixed(4)} Hz · {language === "en" ? "sqrt scale" : "sqrt 标度"}
      </text>
    </>
  );
}

function IdleChart() {
  const { language, t } = useLanguage();
  return (
    <>
      {[0.2, 0.4, 0.6, 0.8].map((p) => (
        <line
          key={p}
          x1={W * p}
          y1={10}
          x2={W * p}
          y2={H - PB}
          stroke="#DCE3EB"
          strokeWidth={0.7}
        />
      ))}
      <text x={W / 2} y={H / 2 - 4} fill="#8A93A8" fontSize={9} textAnchor="middle">
        {t("等待诊断启动")}
      </text>
      <text x={W / 2} y={H / 2 + 10} fill="#B8C2CE" fontSize={7.5} textAnchor="middle">
        {language === "en" ? "Measured spectrum near GMF appears after the core chain" : "核心链完成后, 此处显示 GMF 邻域实测谱"}
      </text>
    </>
  );
}

function SpecNotes({
  gmf,
  reference,
  showViolation,
}: {
  gmf: number | null;
  reference: TheoreticalReference | null;
  showViolation: boolean;
}) {
  const { language } = useLanguage();
  const cand = (needle: string) =>
    reference?.sideband_candidates?.find((c) => c.name.toLowerCase().includes(needle))?.value_hz;
  const fcHz = cand("carrier");
  const planetHz = cand("planet_local") ?? cand("planet_spin");
  const sunHz = cand("sun_local") ?? cand("sun_relative");
  const fmt = (v: number | undefined) => (v != null ? `${v.toFixed(2)} Hz` : "—");
  return (
    <div className="mt-2 pt-2 border-t border-instrument-line text-[11.5px] leading-[1.75] text-ink-600">
      <p>
        <span className="inline-block min-w-[64px] text-ink font-bold tracking-wide">{language === "en" ? "Spectrum" : "图谱说明"}</span>
        {language === "en" ? "The center is theoretical mesh frequency GMF" : "中心为理论啮合频率 GMF"} {gmf != null ? gmf.toFixed(2) : "—"} Hz{language === "en" ? "; " : "，"}
        <i className="inline-block w-[13px] h-[3px] bg-ink align-[3px] mx-1" />
        {language === "en" ? "Dark curve: measured PSD. Sideband spacing indicates modulation source: " : "深色曲线为实测 PSD。边带间距暴露调制源："}
        <span className="text-warn font-semibold">{fmt(fcHz)}</span>={language === "en" ? "carrier" : "载架"} ·{" "}
        <span className="text-warn font-semibold">{fmt(planetHz)}</span>={language === "en" ? "planet" : "行星轮"} ·{" "}
        <span className="text-warn font-semibold">{fmt(sunHz)}</span>={language === "en" ? "sun." : "太阳轮。"}
      </p>
      <p className="mt-1">
        <span className="inline-block min-w-[64px] text-ink font-bold tracking-wide">{language === "en" ? "Overlay" : "叠加交互"}</span>
        {language === "en" ? "Select a hypothesis above to overlay its predicted spectral lines:" : "点击上方假设，图中叠加它预言的谱线族："}
      </p>
      <p className="mt-0.5">
        <i className="inline-block w-[13px] h-[3px] bg-agent align-[3px] mx-1" />
        {language === "en" ? "Orange solid line ✓ = measured peak at a predicted line; supports the hypothesis." : "橙实线✓ = 预言处有实测峰：构成该假设的支持证据。"}
      </p>
      <p className="mt-0.5">
        <i className="inline-block w-[13px] h-[3px] bg-ink-400 align-[3px] mx-1" />
        {language === "en" ? "Gray dashed line = no peak at a predicted line; weakens the hypothesis." : "灰虚线 = 预言处无峰：削弱该假设。"}
      </p>
      {showViolation && (
        <p className="mt-0.5">
          <i className="inline-block w-[6px] h-[6px] rounded-full bg-warn mx-1" />
          {language === "en" ? "Orange dot = violating sideband: a strong line appears where healthy planetary phasing should cancel it. This indicates broken symmetry but does not identify the member." : "橙色点 = 违规边带：健康构型下应被行星相位抵消的位置出现强谱线，说明行星系对称性被破坏——但不能区分来自哪个构件。"}
        </p>
      )}
    </div>
  );
}
