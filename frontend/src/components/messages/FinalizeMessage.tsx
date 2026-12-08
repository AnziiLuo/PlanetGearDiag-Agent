/**
 * `finalize` message — controller `_tool_finalize` 写入.
 *
 * content 形状 (agentic_controller.py:1411-1426):
 * { top_hypothesis, severity, confidence, reasoning, ranking_mismatch?,
 *   auto_critic?, auto_assess_confidence?, hallucinated_tool_use?,
 *   numerical_hallucination?, hallucination_details? ... }
 *
 * 视觉: editorial 档案封页风 — 双 ink 边框 + 大 Fraunces top_hypothesis +
 * 方形 mono caps chip (severity / confidence).
 */
import { Markdown } from "@/components/Markdown";
import { CollapsibleCard } from "@/components/CollapsibleCard";
import { EntryNumber } from "@/components/typo/EntryNumber";
import { TriangleAlertIcon } from "@/components/marks/icons";
import type { AgentMessage } from "@/api/types";
import { EvidenceChip } from "./EvidenceChip";
import { useLanguage } from "@/i18n";
import { formatHypothesisLabel } from "@/lib/hypothesisLabels";

interface Props {
  message: AgentMessage;
}

interface FinalizeContent {
  top_hypothesis?: string;
  severity?: string;
  confidence?: string;
  reasoning?: string;
  discriminating_evidence_ids?: string[];
  ranking_mismatch?: Record<string, unknown> | null;
  auto_critic?: Record<string, unknown> | null;
  auto_assess_confidence?: Record<string, unknown> | null;
  hallucinated_tool_use?: boolean;
  numerical_hallucination?: boolean;
  hallucination_details?: string[];
  [extra: string]: unknown;
}

function confidenceColor(c: string | undefined) {
  switch (c) {
    case "high":
      return "border-ink bg-ink text-paper";
    case "medium":
      return "border-ink text-ink";
    case "low":
      return "border-flag text-flag";
    case "very_low":
      return "border-flag bg-flag text-paper";
    default:
      return "border-rule text-ink-400";
  }
}

function severityColor(s: string | undefined) {
  switch (s) {
    case "severe":
    case "critical":
      return "border-flag bg-flag text-paper";
    case "moderate":
      return "border-flag text-flag";
    case "early":
    case "mild":
      return "border-ink text-ink";
    default:
      return "border-rule text-ink-400";
  }
}

function Chip({
  label,
  value,
  cls,
}: {
  label: string;
  value: string;
  cls: string;
}) {
  return (
    <div className="flex items-baseline gap-2">
      <span className="font-mono text-[10px] tracking-caps uppercase text-ink-400">
        {label}
      </span>
      <span
        className={`border ${cls} px-2 py-0.5 font-mono text-[11px] tracking-entry uppercase`}
      >
        {value}
      </span>
    </div>
  );
}

export function FinalizeMessage({ message }: Props) {
  const { language, t } = useLanguage();
  const c = message.parsed as FinalizeContent;
  const hasHallucination = c.hallucinated_tool_use || c.numerical_hallucination;
  const readableTop = formatHypothesisLabel(c.top_hypothesis, language);
  return (
    <div className="my-4 border-2 border-ink bg-white p-6 shadow-leaf">
      <div className="flex items-baseline gap-3 mb-4 pb-2 rule-h border-0 border-b border-rule">
        <span className="font-mono text-[10px] tracking-caps uppercase text-ink-400">
          §F
        </span>
        <span className="font-mono text-[10px] tracking-caps uppercase text-ink font-medium">
          DIAGNOSTIC VERDICT
        </span>
        <EntryNumber n={message.step_index ?? 0} className="ml-auto" />
      </div>

      <div className="mb-4">
        <div className="font-mono text-[10px] tracking-caps uppercase text-ink-400 mb-1">
          TOP HYPOTHESIS
        </div>
        <div className="font-display text-2xl text-ink leading-tight">
          {readableTop}
        </div>
        {c.top_hypothesis && readableTop !== c.top_hypothesis && (
          <div className="font-mono text-[10.5px] text-ink-400 mt-1">
            {c.top_hypothesis}
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-x-6 gap-y-2 mb-4 pt-3 border-t border-rule">
        <Chip
          label="SEVERITY"
          value={c.severity ?? "—"}
          cls={severityColor(c.severity)}
        />
        <Chip
          label="CONFIDENCE"
          value={c.confidence ?? "—"}
          cls={confidenceColor(c.confidence)}
        />
      </div>

      {c.reasoning && (
        <div className="mt-3">
          <div className="font-mono text-[10px] tracking-caps uppercase text-ink-400 mb-1">
            REASONING
          </div>
          <div className="text-[13px] leading-relaxed">
            <Markdown compact>{c.reasoning}</Markdown>
          </div>
        </div>
      )}

      {(c.discriminating_evidence_ids?.length ?? 0) > 0 && (
        <div className="mt-3 flex flex-wrap gap-1 items-baseline">
          <span className="font-mono text-[10px] tracking-caps uppercase text-ink-400 mr-1">
            {t("判别证据")} :
          </span>
          {c.discriminating_evidence_ids!.map((eid) => (
            <EvidenceChip key={eid} evidenceId={eid} />
          ))}
        </div>
      )}

      {hasHallucination && (
        <div className="mt-4 border-l-2 border-flag bg-flag/5 p-3">
          <div className="flex items-baseline gap-2 mb-2 text-flag">
            <TriangleAlertIcon />
            <span className="font-mono text-[10px] tracking-caps uppercase font-medium">
              {t("自动审计检出可能的幻觉")}
            </span>
          </div>
          {c.hallucination_details && (
            <ul className="list-disc list-inside text-[12px] text-ink-700 space-y-0.5">
              {c.hallucination_details.map((d, i) => (
                <li key={i}>{d}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {(c.auto_critic || c.auto_assess_confidence || c.ranking_mismatch) && (
        <div className="mt-4 border-t border-dashed border-rule pt-3">
          <CollapsibleCard
            accentClass="bg-ink-300"
            title={
              <span className="font-mono text-[10px] tracking-caps uppercase text-ink-400">
                {t("完整 deterministic 审计数据")}
              </span>
            }
          >
            <pre className="text-[11px] bg-paper-deep border border-rule p-2 overflow-x-auto font-mono">
              {JSON.stringify(
                {
                  ranking_mismatch: c.ranking_mismatch,
                  auto_critic: c.auto_critic,
                  auto_assess_confidence: c.auto_assess_confidence,
                },
                null,
                2,
              )}
            </pre>
          </CollapsibleCard>
        </div>
      )}
    </div>
  );
}
