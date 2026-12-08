/**
 * `hypothesis_update` message — controller `_tool_update_hypothesis` 写入.
 * content 形状: { hypothesis, before, after, delta, reason, source_chunk_ids }
 */
import { Markdown } from "@/components/Markdown";
import { EntryNumber } from "@/components/typo/EntryNumber";
import type { AgentMessage } from "@/api/types";
import { useLanguage } from "@/i18n";
import { formatHypothesisLabel } from "@/lib/hypothesisLabels";

interface Props {
  message: AgentMessage;
}

interface HypothesisUpdateContent {
  hypothesis?: string;
  before?: number;
  after?: number;
  delta?: number;
  reason?: string;
  source_chunk_ids?: string[];
}

function fmtScore(n: unknown) {
  return typeof n === "number" ? n.toFixed(2) : "—";
}

export function HypothesisUpdateMessage({ message }: Props) {
  const { language } = useLanguage();
  const c = message.parsed as HypothesisUpdateContent;
  const before = c.before ?? 0;
  const after = c.after ?? 0;
  const up = after >= before;
  const deltaCls = up ? "text-ok" : "text-danger";
  const borderCls = up ? "border-l-ok" : "border-l-danger";
  const readableHyp = formatHypothesisLabel(c.hypothesis, language);
  const deltaNum = typeof c.delta === "number" ? c.delta : after - before;
  const deltaStr = `${deltaNum >= 0 ? "+" : ""}${deltaNum.toFixed(2)}`;

  return (
    <div className={`my-2 border border-rule-strong border-l-[3px] ${borderCls} bg-white p-3 shadow-card`}>
      <div className="flex items-baseline gap-2.5 mb-2 min-w-0">
        <span className="font-mono text-[10px] tracking-caps uppercase text-ink font-medium shrink-0">
          HYPOTHESIS
        </span>
        <span className="text-ink-700 font-medium text-[13px] truncate" title={c.hypothesis ?? undefined}>
          {readableHyp}
        </span>
        {c.hypothesis && readableHyp !== c.hypothesis && (
          <span className="font-mono text-[10px] text-ink-400 truncate hidden sm:inline">
            ({c.hypothesis})
          </span>
        )}
        <EntryNumber n={message.step_index ?? 0} className="ml-auto shrink-0" />
      </div>
      <div className="flex items-baseline gap-2 mb-2">
        <span className="font-mono text-[10px] tracking-caps uppercase text-ink-400">
          SCORE
        </span>
        <span className="font-display text-lg tabular-nums text-ink-400">
          {fmtScore(c.before)}
        </span>
        <span className={`font-display text-lg tabular-nums ${deltaCls}`}>
          → {fmtScore(c.after)}
        </span>
        <span
          className={`font-mono text-[10px] tabular-nums px-1.5 py-0.5 border ${
            up
              ? "border-ok/40 bg-ok/[0.07] text-ok"
              : "border-danger/40 bg-danger/[0.07] text-danger"
          }`}
        >
          Δ{deltaStr}
        </span>
      </div>
      {c.reason && (
        <div className="mt-2 text-[13px] text-ink-700">
          <Markdown compact>{c.reason}</Markdown>
        </div>
      )}
      {c.source_chunk_ids?.length ? (
        <div className="mt-2 font-mono text-[10px] tracking-entry uppercase text-ink-400">
          ANCHORS :{" "}
          <span className="text-ink-600">{c.source_chunk_ids.join(", ")}</span>
        </div>
      ) : null}
    </div>
  );
}
