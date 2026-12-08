/**
 * 通用 ToolCall 消息渲染 - 处理所有 react_* 系列 message_type.
 *
 * content 形状 (controller `_record_step`):
 * { thought, action: {name, args}, observation_status, latency_ms }
 */
import type { ReactNode } from "react";
import { CollapsibleCard } from "@/components/CollapsibleCard";
import { Markdown } from "@/components/Markdown";
import { EntryNumber } from "@/components/typo/EntryNumber";
import {
  BarChartIcon,
  BookIcon,
  CheckIcon,
  DocumentIcon,
  EyeIcon,
  ListIcon,
  NoteIcon,
  ShieldIcon,
  TriangleAlertIcon,
  WrenchIcon,
} from "@/components/marks/icons";
import type { AgentMessage } from "@/api/types";
import { EvidenceChip } from "./EvidenceChip";
import { summarizeObserved } from "./observedSummary";
import { useLanguage } from "@/i18n";
import { formatHypothesisLabel } from "@/lib/hypothesisLabels";

const ACTION_META: Record<
  string,
  { icon: ReactNode; label: string; accent: string }
> = {
  list_skills: { icon: <ListIcon />, label: "list_skills", accent: "bg-ink-300" },
  read_blackboard: {
    icon: <EyeIcon />,
    label: "read_blackboard",
    accent: "bg-ink-300",
  },
  // 下一步 A: accent 语义色对齐 demo —— call_skill=agent 橙 / note_finding=绿 / query_rag=紫
  call_skill: { icon: <WrenchIcon />, label: "call_skill", accent: "bg-agent" },
  query_rag: { icon: <BookIcon />, label: "query_rag", accent: "bg-cat-geo" },
  note_finding: { icon: <NoteIcon />, label: "note_finding", accent: "bg-ok" },
  update_hypothesis: {
    icon: <BarChartIcon />,
    label: "update_hypothesis",
    accent: "bg-flag",
  },
  run_critic: { icon: <ShieldIcon />, label: "run_critic", accent: "bg-ink-600" },
  assess_confidence: {
    icon: <BarChartIcon />,
    label: "assess_confidence",
    accent: "bg-ink-600",
  },
  generate_report: {
    icon: <DocumentIcon />,
    label: "generate_report",
    accent: "bg-ink",
  },
  finalize: { icon: <CheckIcon />, label: "finalize", accent: "bg-ink" },
  parse_error: {
    icon: <TriangleAlertIcon />,
    label: "parse_error",
    accent: "bg-flag",
  },
  llm_error: {
    icon: <TriangleAlertIcon />,
    label: "llm_error",
    accent: "bg-flag",
  },
};

function statusBadge(status?: string | null) {
  if (!status) return null;
  const norm = status.toLowerCase();
  const isValidation =
    norm === "validation_error" ||
    norm === "prerequisite_missing" ||
    norm === "rejected";
  const isError = norm === "error" || norm === "failed" || norm === "llm_error";
  const isOk = norm === "ok" || norm === "passed";
  const cls = isValidation
    ? "border-warn/55 bg-warn/[0.09] text-warn font-medium"
    : isError
      ? "border-danger/50 bg-danger/[0.08] text-danger font-medium"
      : isOk
        ? "border-ok/45 bg-ok/[0.06] text-ok"
        : "border-rule-strong bg-paper-deep text-ink-600";
  return (
    <span
      className={`border ${cls} px-1.5 py-0.5 font-mono text-[10px] tracking-caps uppercase shrink-0`}
    >
      {status}
    </span>
  );
}

function deltaChip(deltaRaw: unknown) {
  const num =
    typeof deltaRaw === "number"
      ? deltaRaw
      : typeof deltaRaw === "string"
        ? Number(deltaRaw)
        : NaN;
  if (!Number.isFinite(num)) return null;
  const positive = num >= 0;
  const formatted = `${positive ? "+" : ""}${Number(num.toFixed(3))}`;
  return (
    <span
      className={`border px-1.5 py-0.5 font-mono text-[10px] tabular-nums shrink-0 ${
        positive
          ? "border-ok/40 bg-ok/[0.07] text-ok"
          : "border-danger/40 bg-danger/[0.07] text-danger"
      }`}
    >
      Δ{formatted}
    </span>
  );
}

interface Props {
  message: AgentMessage;
}

export function ToolCallMessage({ message }: Props) {
  const { language, t } = useLanguage();
  const { parsed, step_index } = message;
  const actionName =
    parsed.action?.name ?? message.message_type.replace(/^react_/, "");
  const meta = ACTION_META[actionName] ?? {
    icon: null,
    label: actionName,
    accent: "bg-ink-300",
  };
  const args = parsed.action?.args ?? {};
  const argsPreview = formatArgsPreview(actionName, args, language);
  const hypDelta =
    actionName === "update_hypothesis" ? deltaChip(args.delta) : null;
  // 下一步 A: step 0 = 确定性核心链, teal 标注 (与 PhaseBand 斜纹同语义)
  const isCoreChain = step_index === 0;
  const obsNorm = (parsed.observation_status ?? "").toLowerCase();
  const statusAccent =
    obsNorm === "validation_error" || obsNorm === "prerequisite_missing" || obsNorm === "rejected"
      ? "bg-warn"
      : obsNorm === "error" || obsNorm === "failed"
        ? "bg-danger"
        : isCoreChain
          ? "bg-flag"
          : meta.accent;
  const compact = parsed.observation_compact ?? null;
  const evidences = compact?.evidences ?? [];

  return (
    <CollapsibleCard
      accentClass={statusAccent}
      badge={<EntryNumber n={step_index ?? 0} />}
      title={
        <span className="flex items-center gap-2 min-w-0">
          {isCoreChain && (
            <span className="font-mono text-[9px] tracking-caps uppercase px-1.5 py-px border border-flag/30 bg-flag/10 text-flag whitespace-nowrap shrink-0">
              CORE CHAIN
            </span>
          )}
          <span className="text-ink-600 shrink-0">{meta.icon}</span>
          <span className="font-mono text-[11px] tracking-entry text-ink shrink-0">
            {meta.label}
          </span>
          {argsPreview && (
            <span
              className="text-ink-600 truncate text-[11.5px] font-mono"
              title={typeof args.name === "string" ? args.name : argsPreview}
            >
              {argsPreview}
            </span>
          )}
          {hypDelta}
          {statusBadge(parsed.observation_status)}
        </span>
      }
      summary={
        parsed.latency_ms ? `${(parsed.latency_ms / 1000).toFixed(1)}s` : null
      }
    >
      {/* P2-1 三层结构: 摘要行 (observation 模板渲染) → 数据行 (mono) → THOUGHT/ARGS 折叠 */}
      {evidences.map((ev) => {
        const s = summarizeObserved(ev.method, ev.observed ?? {}, language);
        if (!s) return null;
        return (
          <div key={ev.evidence_id} className="mb-2">
            {s.summary && (
              <div className="text-[12.5px] text-ink-700 leading-snug">{s.summary}</div>
            )}
            {s.dataLine && (
              <div className="mt-1 font-mono text-[11px] text-ink-600 bg-paper-deep border-l-2 border-rule-strong px-2 py-1">
                {s.dataLine}
              </div>
            )}
          </div>
        );
      })}
      {compact?.answer_preview && (
        <div className="mb-2 text-[12px] text-ink-700 leading-snug border-l-2 border-cat-geo/50 pl-2">
          {compact.answer_preview}
        </div>
      )}
      {(compact?.evidence_ids?.length ?? 0) > 0 && (
        <div className="mb-2 flex flex-wrap gap-1 items-baseline">
          <span className="font-mono text-[9px] tracking-caps uppercase text-ink-400 mr-1">
            EVIDENCE
          </span>
          {compact!.evidence_ids!.map((eid) => (
            <EvidenceChip key={eid} evidenceId={eid} />
          ))}
        </div>
      )}
      {parsed.thought && (
        <details className="mb-2 group">
          <summary className="font-mono text-[10px] tracking-caps uppercase text-ink-400 cursor-pointer select-none hover:text-agent inline-flex items-center gap-1">
            <span className="inline-block transition-transform group-open:rotate-90">
              ▸
            </span>
            {t("LLM 分析全文")}
          </summary>
          <div className="mt-1 border-l-2 border-dotted border-rule-strong pl-2.5">
            <Markdown compact>{parsed.thought}</Markdown>
          </div>
        </details>
      )}
      {Object.keys(args).length > 0 && (
        <details className="mb-2 group">
          <summary className="font-mono text-[10px] tracking-caps uppercase text-ink-400 cursor-pointer select-none hover:text-ink inline-flex items-center gap-1">
            <span className="inline-block transition-transform group-open:rotate-90">
              ▸
            </span>
            ARGS ({Object.keys(args).length})
          </summary>
          <pre className="mt-1 text-[11px] bg-paper-deep border border-rule p-2 overflow-x-auto font-mono">
            {JSON.stringify(args, null, 2)}
          </pre>
        </details>
      )}
      {parsed.observation_status && (
        <div className="font-mono text-[10px] tracking-caps uppercase text-ink-400">
          OBSERVATION_STATUS · {parsed.observation_status}
          {parsed.latency_ms ? ` · LATENCY ${parsed.latency_ms}MS` : ""}
        </div>
      )}
    </CollapsibleCard>
  );
}

function formatArgsPreview(
  actionName: string,
  args: Record<string, unknown>,
  language: "zh" | "en",
): string {
  switch (actionName) {
    case "call_skill":
      return String(args.name ?? "");
    case "query_rag": {
      const q = String(args.question ?? "");
      return q.length > 80 ? q.slice(0, 80) + "…" : q;
    }
    case "note_finding": {
      const t = String(args.text ?? "");
      return t.length > 80 ? t.slice(0, 80) + "…" : t;
    }
    case "update_hypothesis": {
      const rawName = String(args.name ?? args.hypothesis ?? "");
      return rawName ? formatHypothesisLabel(rawName, language, { compact: true }) : "";
    }
    case "assess_confidence": {
      const rawName = String(args.hypothesis ?? args.name ?? "");
      return rawName ? formatHypothesisLabel(rawName, language, { compact: true }) : "";
    }
    default:
      return "";
  }
}
