/**
 * `hypothesis_update` message — controller `_tool_update_hypothesis` 写入.
 * content 形状: { hypothesis, before, after, delta, reason, source_chunk_ids }
 */
import { Markdown } from "@/components/Markdown";
import { EntryNumber } from "@/components/typo/EntryNumber";
import type { AgentMessage } from "@/api/types";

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
  const c = message.parsed as HypothesisUpdateContent;
  const before = c.before ?? 0;
  const after = c.after ?? 0;
  const up = after >= before;
  const deltaCls = up ? "text-ink" : "text-flag";

  return (
    <div className="my-2 border border-rule-strong border-l-2 border-l-ink bg-white p-3 shadow-card">
      <div className="flex items-baseline gap-3 mb-2">
        <span className="font-mono text-[10px] tracking-caps uppercase text-ink font-medium">
          HYPOTHESIS
        </span>
        <span className="text-ink-600 text-[13px]">{c.hypothesis ?? "?"}</span>
        <EntryNumber n={message.step_index ?? 0} className="ml-auto" />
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
        <span className="font-mono text-[10px] tracking-caps uppercase text-ink-400">
          Δ {c.delta?.toFixed?.(2) ?? c.delta}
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
