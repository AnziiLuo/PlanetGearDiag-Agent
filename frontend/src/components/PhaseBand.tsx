/**
 * 推理阶段仪表 — 把 ReAct 循环外化 (前端修改建议.md §一.2).
 *
 * - 步数预算分区: 探索 ≤40% / 定位 40–80% / 收尾 ≥80% (对齐 controller._budget_phase_hint)
 * - 橙色光标 = agent 当前位置; 左端 teal 斜纹徽标 = 确定性核心链已执行
 * - 当前 thought 单行滚动展示 (完整 thought 在消息卡内折叠可读)
 */
import { useMemo, useState } from "react";
import type { AgentMessage } from "@/api/types";
import { useLanguage } from "@/i18n";

interface Props {
  messages: AgentMessage[];
  maxSteps: number;
  streaming: boolean;
}

export function PhaseBand({ messages, maxSteps, streaming }: Props) {
  const { language, t } = useLanguage();
  const [expanded, setExpanded] = useState(false);
  const { stepIndex, coreDone, lastThought, lastAction } = useMemo(() => {
    let step = 0;
    let core = 0;
    let thought = "";
    let action = "";
    for (const m of messages) {
      if (m.step_index > step) step = m.step_index;
      if (m.step_index === 0) core += 1;
      if (m.parsed.thought) thought = m.parsed.thought;
      if (m.parsed.action?.name) {
        const args = m.parsed.action.args as { name?: string } | undefined;
        action =
          m.parsed.action.name === "call_skill" && args?.name
            ? String(args.name)
            : m.parsed.action.name;
      }
    }
    return { stepIndex: step, coreDone: core, lastThought: thought, lastAction: action };
  }, [messages]);

  const progress = Math.min((stepIndex / Math.max(maxSteps, 1)) * 100, 100);

  return (
    <div className="px-4 pt-2 pb-1.5 border-b border-rule bg-paper">
      <div className="relative h-[22px] border border-rule-strong bg-paper-soft flex overflow-hidden">
        {/* 核心链徽标区 (确定性执行, teal 斜纹, 下一步 C: 随 6 步核心链逐条推进) */}
        {coreDone > 0 && (
          <div
            className="absolute inset-y-0 left-0 transition-all duration-slow"
            title={language === "en" ? `Deterministic core ${Math.min(coreDone, 6)}/6 (no LLM decision)` : `确定性核心链 ${Math.min(coreDone, 6)}/6 (非 LLM 决策)`}
            style={{
              width: `${(Math.min(coreDone, 6) / 6) * 9}%`,
              background:
                "repeating-linear-gradient(-45deg, rgba(31,80,84,.18) 0 5px, transparent 5px 10px)",
            }}
          />
        )}
        <div
          className="absolute inset-y-0 left-0 bg-agent/10 border-r-2 border-agent transition-all duration-slow"
          style={{ width: `${progress}%` }}
        />
        <div className="w-[40%] border-r border-dotted border-rule-strong relative">
          <span className="absolute top-[3px] left-2 text-[9px] tracking-caps text-ink-400">{t("探索 ≤40%")}</span>
        </div>
        <div className="w-[40%] border-r border-dotted border-rule-strong relative">
          <span className="absolute top-[3px] left-2 text-[9px] tracking-caps text-ink-400">{t("定位 40–80%")}</span>
        </div>
        <div className="w-[20%] relative">
          <span className="absolute top-[3px] left-2 text-[9px] tracking-caps text-ink-400">{t("收尾")}</span>
        </div>
      </div>
      <div className="flex items-baseline gap-3 mt-1">
        <span className="font-mono text-[10px] text-ink-600 tabular-nums shrink-0">
          step {stepIndex}/{maxSteps}
        </span>
        {streaming && lastAction && (
          <span className="text-[10px] px-2 py-px border border-agent text-agent rounded-full whitespace-nowrap pulse-agent shrink-0">
            ▸ {lastAction}
          </span>
        )}
        {lastThought ? (
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            title={
              expanded
                ? language === "en"
                  ? "Click to collapse step summary"
                  : "点击收起阶段摘要"
                : lastThought
            }
            className={`flex-1 min-w-0 text-left text-[11.5px] text-ink-600 hover:text-ink transition-colors group flex items-baseline gap-1.5 ${
              expanded ? "whitespace-normal leading-relaxed py-0.5" : ""
            }`}
          >
            <span
              className={`flex-1 min-w-0 ${
                expanded ? "break-words" : "whitespace-nowrap overflow-hidden text-ellipsis block"
              }`}
            >
              {lastThought}
              {streaming && (
                <span className="inline-block w-[6px] h-[11px] bg-agent align-[-1px] ml-0.5 animate-pulse" />
              )}
            </span>
            <span className="font-mono text-[9.5px] text-ink-400 group-hover:text-agent shrink-0 select-none">
              {expanded ? "▴" : "▾"}
            </span>
          </button>
        ) : (
          <span className="flex-1 text-[11.5px] text-ink-600 whitespace-nowrap overflow-hidden text-ellipsis">
            {streaming ? t("controller 启动中…") : ""}
            {streaming && (
              <span className="inline-block w-[6px] h-[11px] bg-agent align-[-1px] ml-0.5 animate-pulse" />
            )}
          </span>
        )}
      </div>
    </div>
  );
}
