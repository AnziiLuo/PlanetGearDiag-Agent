/**
 * `report_draft` message — controller `_tool_generate_report` 写入.
 * content 形状: { report_id, report_status, validation_status,
 *               section_count, claim_count, main_figure_count, markdown_path }
 */
import { EntryNumber } from "@/components/typo/EntryNumber";
import type { AgentMessage } from "@/api/types";

interface Props {
  message: AgentMessage;
}

interface ReportDraftContent {
  report_id?: string;
  report_status?: string;
  validation_status?: string;
  section_count?: number;
  claim_count?: number;
  main_figure_count?: number;
  markdown_path?: string | null;
}

function Metric({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex flex-col">
      <span className="font-mono text-[9px] tracking-caps uppercase text-ink-400">
        {label}
      </span>
      <span className="font-mono text-[14px] text-ink tabular-nums">
        {value}
      </span>
    </div>
  );
}

export function ReportDraftMessage({ message }: Props) {
  const c = message.parsed as ReportDraftContent;
  return (
    <div className="my-2 border border-rule-strong border-l-2 border-l-ink bg-white p-3 shadow-card">
      <div className="flex items-baseline gap-3 mb-3">
        <span className="font-mono text-[10px] tracking-caps uppercase text-ink font-medium">
          REPORT DRAFT
        </span>
        <EntryNumber n={message.step_index ?? 0} className="ml-auto" />
      </div>
      <div className="space-y-2">
        <div className="font-mono text-[11px]">
          <span className="text-[10px] tracking-caps uppercase text-ink-400">
            REPORT_ID :
          </span>{" "}
          <code className="bg-paper-deep px-1.5 py-0.5 text-ink">
            {c.report_id ?? "?"}
          </code>
        </div>
        <div className="flex divide-x divide-rule border-t border-rule pt-2">
          <div className="pr-4">
            <Metric label="SECTIONS" value={c.section_count ?? "?"} />
          </div>
          <div className="px-4">
            <Metric label="CLAIMS" value={c.claim_count ?? "?"} />
          </div>
          <div className="pl-4">
            <Metric label="FIGURES" value={c.main_figure_count ?? "?"} />
          </div>
        </div>
        {c.validation_status && (
          <div className="font-mono text-[10px] tracking-caps uppercase text-ink-400">
            VALIDATION :{" "}
            <span className="text-ink">{c.validation_status}</span>
          </div>
        )}
      </div>
    </div>
  );
}
