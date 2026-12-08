/**
 * 通用 error 消息 - 处理 react_parse_error / react_llm_error 等异常 message.
 *
 * content 形状仍是 `_record_step` 标准形态: { thought, action, observation_status, ...}
 * 但通常 observation_status='error', action.args 包含 error 详情.
 */
import { CollapsibleCard } from "@/components/CollapsibleCard";
import { EntryNumber } from "@/components/typo/EntryNumber";
import { TriangleAlertIcon } from "@/components/marks/icons";
import type { AgentMessage } from "@/api/types";
import { useLanguage } from "@/i18n";

interface Props {
  message: AgentMessage;
}

export function ErrorMessage({ message }: Props) {
  const { language } = useLanguage();
  const { parsed, step_index } = message;
  const label = message.message_type.replace(/^react_/, "");
  const args = parsed.action?.args ?? {};
  const summary =
    typeof args.error === "string"
      ? args.error
      : typeof args.message === "string"
        ? args.message
        : "";

  return (
    <CollapsibleCard
      accentClass="bg-danger"
      badge={<EntryNumber n={step_index ?? 0} />}
      title={
        <span className="flex items-center gap-2 text-danger min-w-0">
          <TriangleAlertIcon />
          <span className="font-mono text-[11px] tracking-entry uppercase shrink-0">
            {label}
          </span>
          {summary && (
            <span className="text-ink-600 truncate font-mono text-[11px] normal-case">
              {summary}
            </span>
          )}
        </span>
      }
    >
      {parsed.thought && (
        <div className="mb-2 text-[13px] text-ink-700">{parsed.thought}</div>
      )}
      <details className="group">
        <summary className="font-mono text-[10px] tracking-caps uppercase text-ink-400 cursor-pointer select-none hover:text-ink inline-flex items-center gap-1">
          <span className="inline-block transition-transform group-open:rotate-90">
            ▸
          </span>
          {language === "en" ? "ERROR DETAILS" : "ERROR 详情"}
        </summary>
        <pre className="mt-1 text-[11px] bg-flag/5 border border-flag/30 p-2 overflow-x-auto font-mono text-ink">
          {JSON.stringify(args, null, 2)}
        </pre>
      </details>
    </CollapsibleCard>
  );
}
