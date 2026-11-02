/**
 * `finding` message — controller `_tool_note_finding` 写入.
 * content 形状: { text, evidence_ids, source_chunk_ids }
 */
import { Markdown } from "@/components/Markdown";
import { EntryNumber } from "@/components/typo/EntryNumber";
import type { AgentMessage } from "@/api/types";
import { EvidenceChip } from "./EvidenceChip";

interface Props {
  message: AgentMessage;
}

interface FindingContent {
  text?: string;
  evidence_ids?: string[];
  source_chunk_ids?: string[];
}

export function FindingMessage({ message }: Props) {
  const c = message.parsed as FindingContent;
  return (
    <div className="my-2 border border-rule-strong border-l-2 border-l-flag bg-white p-3 shadow-card">
      <div className="flex items-baseline gap-3 mb-2">
        <span className="font-mono text-[10px] tracking-caps uppercase text-flag font-medium">
          FINDING
        </span>
        <EntryNumber n={message.step_index ?? 0} />
      </div>
      {c.text && <Markdown compact>{c.text}</Markdown>}
      {(c.evidence_ids?.length || c.source_chunk_ids?.length) ? (
        <div className="mt-3 space-y-1 font-mono text-[10px] tracking-entry text-ink-400">
          {c.evidence_ids?.length ? (
            <div className="flex flex-wrap gap-1 items-baseline">
              <span className="uppercase mr-1">EVIDENCE :</span>
              {c.evidence_ids.map((eid) => (
                <EvidenceChip key={eid} evidenceId={eid} />
              ))}
            </div>
          ) : null}
          {c.source_chunk_ids?.length ? (
            <div>
              <span className="uppercase">RAG CHUNKS :</span>{" "}
              <span className="text-ink-600">{c.source_chunk_ids.join(", ")}</span>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
