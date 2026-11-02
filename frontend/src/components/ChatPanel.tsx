/**
 * 右侧主对话区 - 纯渲染 (stream 已提升到 App 层).
 *
 * 设计:
 * - 顶部状态 banner: streaming / done / errored + run_id, editorial mono caps
 * - 中部 message list: 按 step_index 顺序
 * - 自动滚到底: 新 message 来时若用户接近底部就跟随, 否则不打扰
 */
import { useEffect, useMemo, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import type { StreamStatus } from "@/runtime/useAgenticStream";
import type { AgentMessage } from "@/api/types";
import { getAgenticRun } from "@/api/agentic";
import { renderMessage } from "./messages";
import { SessionIdContext } from "./messages/SessionContext";
import { EmptyState } from "./EmptyState";
import { PhaseBand } from "./PhaseBand";
import { TriangleAlertIcon } from "@/components/marks/icons";
import { useLanguage } from "@/i18n";

interface Props {
  runId: string | null;
  messages: AgentMessage[];
  status: StreamStatus;
  errorEvent: Event | null;
}

export function ChatPanel({ runId, messages, status, errorEvent }: Props) {
  const { language, t } = useLanguage();
  const containerRef = useRef<HTMLDivElement | null>(null);

  // max_steps 供 PhaseBand 预算分区 (取不到时退 40 = controller 默认)
  const run = useQuery({
    queryKey: ["agentic-run", runId],
    queryFn: () => getAgenticRun(runId as string),
    enabled: runId != null,
  });
  const maxSteps = run.data?.max_steps ?? 40;

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
    if (nearBottom) el.scrollTop = el.scrollHeight;
  }, [messages.length]);

  const statusBanner = useMemo(() => {
    if (!runId) return null;
    const tone =
      status === "errored" ? "text-flag" : "text-ink";
    const label =
      status === "streaming"
        ? (language === "en" ? "● STREAMING" : "● 诊断中")
        : status === "done"
          ? (language === "en" ? "✓ COMPLETED" : "✓ 已完成")
          : status === "errored"
            ? (language === "en" ? "✕ DISCONNECTED" : "✕ 已断开")
            : (language === "en" ? "○ IDLE" : "○ 待命");
    return (
      <div className="px-4 py-2 bg-paper rule-double border-t-0 border-b flex items-center gap-4">
        <span
          className={`font-mono text-[10px] tracking-caps uppercase font-medium ${tone}`}
        >
          {label}
        </span>
        <span className="font-mono text-[10px] tracking-caps uppercase text-ink-400 truncate">
          {runId}
        </span>
        <span className="ml-auto font-mono text-[10px] tracking-caps uppercase text-ink-400">
          {language === "en" ? `${messages.length} MSG${messages.length !== 1 ? "S" : ""}` : `${messages.length} 条消息`}
        </span>
        {errorEvent && status === "streaming" && (
          <span className="flex items-center gap-1 font-mono text-[10px] tracking-caps uppercase text-flag">
            <TriangleAlertIcon size={11} /> {language === "en" ? "RECONNECTING" : "重新连接中"}
          </span>
        )}
      </div>
    );
  }, [runId, status, messages.length, errorEvent, language]);

  if (!runId) return <EmptyState />;

  return (
    <div className="flex flex-col h-full bg-paper">
      {statusBanner}
      <PhaseBand messages={messages} maxSteps={maxSteps} streaming={status === "streaming"} />
      <div ref={containerRef} className="flex-1 overflow-y-auto px-5 py-4">
        {language === "en" && messages.some((m) => m.parsed.output_language !== "en") && (
          <div className="mb-3 border-l-2 border-rule-strong bg-paper-deep px-3 py-2 text-[11px] text-ink-600">
            Earlier diagnostic text retains its original language. Switching the interface does not translate recorded analysis.
          </div>
        )}
        {messages.length === 0 && (
          <div className="text-center mt-16 text-ink-400">
            <div className="font-mono text-[10px] tracking-caps uppercase mb-2">
              {language === "en" ? "AWAITING FIRST STEP" : "等待首个步骤"}
            </div>
            <div className="font-display italic text-[13px]">
              {t("controller 启动中, 通常 5–15 秒")}
            </div>
          </div>
        )}
        <SessionIdContext.Provider value={run.data?.session_id ?? null}>
          {messages.map((m) => (
            <div key={m.agent_message_id}>{renderMessage(m)}</div>
          ))}
        </SessionIdContext.Provider>
      </div>
    </div>
  );
}
