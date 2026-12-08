/**
 * 候选假设面板 — agent 信念的常驻可视化 (前端修改建议.md §一.1).
 *
 * - 条形榜: 分数条 slow 过渡 + 排名互换 (flex order); 涨绿跌红; MED/LOW 徽章
 * - 判别闸: top-2 分差 < 0.15 且 top ≥ 0.4 时面板琥珀脉冲 (globals.css .gate-on)
 * - 点击假设 → 通知 SpectrumPanel 叠加其预言谱线族
 * - idle (无数据/未启动): 提示文案
 */
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, type ReactNode } from "react";
import { listHypotheses, type HypothesisRecord } from "@/api/hypotheses";
import { useLanguage } from "@/i18n";
import { formatHypothesisLabel } from "@/lib/hypothesisLabels";
import type { ReplayFrame } from "./useScoreReplay";

/** 假设 → 分类色 (tailwind cat.*), 未列出的归 other. */
const HYP_COLOR: Record<string, string> = {
  planet_gear_local_fault: "bg-cat-planet",
  sun_gear_local_fault: "bg-cat-sun",
  ring_gear_local_fault: "bg-cat-ring",
  input_shaft_or_sun_geometric_deviation: "bg-cat-geo",
  planet_load_sharing_inequality: "bg-signal-amber",
  planet_bearing_fault: "bg-cat-bearing",
  carrier_modulation_only: "bg-cat-carrier",
};

// top5 之外基本是停在先验态的低分假设 (评分修复后分差已拉开), 支持证据弱、
// 无判别价值 —— 底部保留"其余 N 个已折叠"提示, 信息不丢。审计全量视图走报告
// 假设-证据矩阵 (≤8) 或 evidence-map API。
const SHOW_TOP_N = 5;

interface Props {
  sessionId: string | null;
  streaming: boolean;
  selected: string | null;
  onSelect: (name: string) => void;
  /** 方案 A 回放: 每次轮询到新分数时采样 (AnalysisColumn 提供) */
  onSample?: (hyps: HypothesisRecord[]) => void;
  /** 回放中: 用录制帧覆盖 live 数据驱动条形动画 */
  replayFrame?: ReplayFrame | null;
  /** 标题行右侧的回放控制按钮 (诊断结束后由 AnalysisColumn 注入) */
  headerExtra?: ReactNode;
}

export function HypothesisPanel({
  sessionId,
  streaming,
  selected,
  onSelect,
  onSample,
  replayFrame,
  headerExtra,
}: Props) {
  const { language, t } = useLanguage();
  const query = useQuery({
    queryKey: ["hypotheses", sessionId, language],
    queryFn: () => listHypotheses(sessionId as string, language),
    enabled: sessionId != null,
    // streaming 期 4s 轮询; 非 streaming 但还没拿到数据 (如后端重启后) 也低频自愈
    refetchInterval: (q) =>
      streaming ? 4000 : (q.state.data?.length ?? 0) > 0 ? false : 8000,
  });
  // 记住上一轮分数, 用于涨跌变色
  const prevScores = useRef<Record<string, number>>({});

  // 方案 A: 轮询到新数据 → 采样一帧 (去重在 hook 内做)
  useEffect(() => {
    if (onSample && query.data && query.data.length > 0) onSample(query.data);
  }, [onSample, query.data]);

  const liveHyps = [...(query.data ?? [])].sort((a, b) => b.current_score - a.current_score);
  // 回放中: 帧数据覆盖 live (只覆盖分数/置信度, description 等静态字段从 live 取)
  const hyps: HypothesisRecord[] = replayFrame
    ? replayFrame.h
        .map((f) => {
          const base = liveHyps.find((x) => x.name === f.n);
          return {
            ...(base ?? ({ hypothesis_id: f.n, session_id: sessionId ?? "", name: f.n, description: null, prior: 0, supporting_evidence_ids: null, contradicting_evidence_ids: null, status: "active" } as HypothesisRecord)),
            current_score: f.s,
            confidence_level: f.c,
          };
        })
        .sort((a, b) => b.current_score - a.current_score)
    : liveHyps;
  const shown = hyps.slice(0, SHOW_TOP_N);
  const gateOn =
    shown.length >= 2 &&
    shown[0].current_score >= 0.4 &&
    shown[0].current_score - shown[1].current_score < 0.15;

  const rows = shown.map((h) => {
    const prev = prevScores.current[h.name];
    const delta = prev == null ? 0 : h.current_score - prev;
    return { h, delta };
  });
  // 渲染后更新缓存 (直接同步写 ref 即可, 不触发重渲染)
  prevScores.current = Object.fromEntries(hyps.map((h) => [h.name, h.current_score]));

  return (
    <div
      className={`border border-rule bg-paper-soft shadow-card p-3.5 mb-4 ${gateOn ? "gate-on" : ""}`}
    >
      <h2 className="font-display text-[13px] font-semibold border-b border-rule pb-1.5 mb-2.5 flex items-baseline gap-2">
        {t("候选假设")}
        <span className="font-mono text-[9px] tracking-caps uppercase text-ink-400 font-semibold">
          {replayFrame ? "belief · replay" : "belief · live"}
        </span>
        {headerExtra && <span className="ml-auto">{headerExtra}</span>}
      </h2>
      {gateOn && (
        <div className="text-[11px] text-warn mb-2">
          {language === "en" ? "⚖ Discrimination gate: top-two score gap < 0.15 — agent is seeking discriminating evidence" : "⚖ 判别闸：top-2 分差 < 0.15 — agent 正在寻找判别性证据"}
        </div>
      )}
      {sessionId == null ? (
        <div className="text-[11.5px] text-ink-400 py-3 text-center">
          {language === "en" ? "Waiting for diagnosis — hypothesis scores will update here" : "等待诊断启动 — 假设信念将在此实时更新"}
        </div>
      ) : hyps.length === 0 ? (
        /* 下一步 D: session 已建但假设未落库 → skeleton 脉冲占位 */
        <div className="flex flex-col gap-1.5 py-1" aria-hidden="true">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="grid grid-cols-[148px_1fr_42px] gap-2 items-center">
              <span className="h-[10px] bg-ink-300/30 animate-pulse rounded-sm" />
              <span className="h-[13px] bg-paper-deep border border-rule animate-pulse" />
              <span className="h-[10px] bg-ink-300/30 animate-pulse rounded-sm" />
            </div>
          ))}
        </div>
      ) : (
        <div className="flex flex-col">
          {rows.map(({ h, delta }) => (
            <HypRow
              key={h.name}
              hyp={h}
              delta={delta}
              language={language}
              selected={selected === h.name}
              onSelect={() => onSelect(h.name)}
            />
          ))}
          {hyps.length > SHOW_TOP_N && (
            <div className="text-[10px] text-ink-400 mt-1">
              {language === "en" ? `${hyps.length - SHOW_TOP_N} lower-scoring hypotheses collapsed` : `其余 ${hyps.length - SHOW_TOP_N} 个低分假设已折叠`}
            </div>
          )}
        </div>
      )}
      <div className="mt-2 text-[10.5px] text-ink-400">
        {language === "en" ? "Select a hypothesis to overlay its predicted spectral lines" : "点击假设 → 频谱观测中叠加其预言谱线族"}
      </div>
    </div>
  );
}

function HypRow({
  hyp,
  delta,
  language,
  selected,
  onSelect,
}: {
  hyp: HypothesisRecord;
  delta: number;
  language: "zh" | "en";
  selected: boolean;
  onSelect: () => void;
}) {
  const color = HYP_COLOR[hyp.name] ?? "bg-cat-other";
  const displayLabel = formatHypothesisLabel(hyp.name, language, { compact: true });
  const fullLabel = formatHypothesisLabel(hyp.name, language);
  const tooltip = hyp.description
    ? `${fullLabel} (${hyp.name}) — ${hyp.description}`
    : `${fullLabel} (${hyp.name})`;
  const scoreTone =
    delta > 0.001 ? "text-ok font-semibold" : delta < -0.001 ? "text-danger font-semibold" : "text-ink-600";
  const badge =
    hyp.confidence_level === "high" ? (
      <span className="text-[8px] px-1 rounded-sm bg-ok/15 text-ok font-semibold shrink-0">HIGH</span>
    ) : hyp.confidence_level === "medium" ? (
      <span className="text-[8px] px-1 rounded-sm bg-warn/15 text-warn font-semibold shrink-0">MED</span>
    ) : (
      <span className="text-[8px] px-1 rounded-sm bg-ink-400/15 text-ink-400 font-semibold shrink-0">LOW</span>
    );
  return (
    <button
      onClick={onSelect}
      title={tooltip}
      className={`grid grid-cols-[148px_1fr_42px] gap-2 items-center py-1 text-left hover:bg-ink/[.03] transition-colors ${
        selected ? "bg-ink/[.04]" : ""
      }`}
    >
      <span
        className={`text-[11px] flex items-center gap-1 min-w-0 ${
          selected ? "text-agent font-bold" : "text-ink-700"
        }`}
      >
        <span className="truncate">{displayLabel}</span>
        {badge}
      </span>
      <span className="h-[13px] bg-paper-deep border border-rule relative block">
        <span
          className={`absolute inset-y-0 left-0 ${color} transition-all duration-slow`}
          style={{ width: `${Math.min(hyp.current_score * 100, 100).toFixed(1)}%` }}
        >
          {/* 下一步 B: 分数变化 → key 重建 → 一次性白光衰减 */}
          {delta !== 0 && (
            <span
              key={hyp.current_score}
              className="absolute inset-0 bg-white bar-bump pointer-events-none"
            />
          )}
        </span>
      </span>
      <span className={`font-mono text-[11px] text-right tabular-nums ${scoreTone}`}>
        {hyp.current_score.toFixed(2)}
      </span>
    </button>
  );
}
