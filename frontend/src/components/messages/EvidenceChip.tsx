/**
 * EvidenceChip — 证据溯源 chip + 纯 CSS hover 证据卡 (P2-2, 前端修改建议 §五).
 *
 * hover 时按 session 拉一次 evidence 全量 (React Query 缓存共享), 按 id 取该条,
 * 弹卡显示 method / evidence_type / confidence + observedSummary 摘要。
 */
import { useQuery } from "@tanstack/react-query";
import { listEvidence } from "@/api/evidence";
import { useSessionId } from "./SessionContext";
import { summarizeObserved } from "./observedSummary";
import { useLanguage } from "@/i18n";

export function EvidenceChip({ evidenceId }: { evidenceId: string }) {
  const { language, t } = useLanguage();
  const sessionId = useSessionId();
  const query = useQuery({
    queryKey: ["evidence", sessionId],
    queryFn: () => listEvidence(sessionId as string),
    enabled: sessionId != null,
    staleTime: 30_000,
  });
  const ev = query.data?.find((e) => e.evidence_id === evidenceId) ?? null;
  const summary = ev ? summarizeObserved(ev.method, ev.observed ?? {}, language) : null;

  return (
    <span className="relative inline-block group align-baseline">
      <span className="inline-block font-mono text-[10px] px-1.5 border border-dotted border-rule-strong text-flag cursor-help group-hover:bg-paper-deep group-hover:border-solid transition-colors">
        {evidenceId.length > 22 ? `${evidenceId.slice(0, 11)}…${evidenceId.slice(-6)}` : evidenceId}
      </span>
      <span className="hidden group-hover:block absolute z-30 left-0 top-[130%] w-[320px] bg-paper-soft border border-rule-strong shadow-leaf p-2.5 text-left">
        {ev ? (
          <>
            <span className="block font-mono text-[10px] tracking-caps uppercase text-ink-400 mb-1">
              {ev.method} · {ev.evidence_type} · conf {ev.confidence_hint?.toFixed(2)}
            </span>
            {summary?.summary && (
              <span className="block text-[11.5px] text-ink-700 leading-snug mb-1">{summary.summary}</span>
            )}
            {summary?.dataLine && (
              <span className="block font-mono text-[10.5px] text-ink-600 bg-paper-deep border-l-2 border-rule-strong px-1.5 py-0.5">
                {summary.dataLine}
              </span>
            )}
            {ev.supports?.length > 0 && (
              <span className="block mt-1 text-[10px] text-ink-400">
                supports: {ev.supports.map((s) => `${s.hypothesis}(+${s.support_strength})`).join(", ")}
              </span>
            )}
          </>
        ) : (
          <span className="block text-[11px] text-ink-400">
            {sessionId == null ? (language === "en" ? "Unknown session; lookup unavailable" : "session 未知, 无法回查") : query.isLoading ? t("加载中…") : (language === "en" ? "Evidence not found in this session" : "本 session 未找到该 evidence")}
          </span>
        )}
      </span>
    </span>
  );
}

/** 把文本里的 EV_ id 替换为 chip (Finding/Finalize 正文用). */
export function renderTextWithEvidenceChips(text: string) {
  const parts = text.split(/(EV_[A-Za-z0-9_]+)/g);
  return parts.map((p, i) =>
    /^EV_[A-Za-z0-9_]+$/.test(p) ? <EvidenceChip key={`${p}-${i}`} evidenceId={p} /> : p,
  );
}
