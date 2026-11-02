/**
 * 监听 agent stream, finalize 后自动 export HTML 报告并暴露 iframe URL.
 *
 * 触发逻辑:
 *  - 从 messages 中找最后一条 `report_draft` (含 report_id)
 *  - 当看到 `finalize` 或 streamStatus 变为 done 时触发 export(format=html)
 *  - 同一 report_id 只 export 一次 (triggeredFor ref 去重)
 *  - 切 runId 自动重置
 *
 * 报告 id 取最新一条 report_draft —— LLM 可能多次 generate_report,
 * 我们要的是它最后一次确认要落的 draft.
 */
import { useEffect, useRef, useState } from "react";
import { exportReport, reportExportContentUrl } from "@/api/reports";
import type { AgentMessage } from "@/api/types";
import type { StreamStatus } from "./useAgenticStream";

export type ReportExportStatus = "idle" | "exporting" | "ready" | "errored";

export interface UseReportAutoExportResult {
  status: ReportExportStatus;
  iframeUrl: string | null;
  reportId: string | null;
  error: string | null;
}

function findLatestReportId(messages: AgentMessage[]): string | null {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m.message_type !== "report_draft") continue;
    const rid = (m.parsed as { report_id?: unknown }).report_id;
    if (typeof rid === "string" && rid) return rid;
  }
  return null;
}

export function useReportAutoExport(
  runId: string | null,
  messages: AgentMessage[],
  streamStatus: StreamStatus,
): UseReportAutoExportResult {
  const [status, setStatus] = useState<ReportExportStatus>("idle");
  const [iframeUrl, setIframeUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // 记录已触发 export 的 report_id, 防重复
  const triggeredFor = useRef<string | null>(null);

  const latestReportId = findLatestReportId(messages);
  const finalized = messages.some((m) => m.message_type === "finalize");

  // 切 runId 清状态
  useEffect(() => {
    triggeredFor.current = null;
    setStatus("idle");
    setIframeUrl(null);
    setError(null);
  }, [runId]);

  useEffect(() => {
    if (!runId || !latestReportId) return;
    // 没看到 finalize 且流没结束, 还在跑, 等
    if (!finalized && streamStatus !== "done") return;
    if (triggeredFor.current === latestReportId) return;
    triggeredFor.current = latestReportId;

    setStatus("exporting");
    setError(null);
    // include_citations=false: NotebookLM 引用列表反查内部 document_id 经常失败,
    // 且 markdown 版报告本来就不含此节, HTML 版保持一致.
    exportReport(latestReportId, { format: "html", include_citations: false })
      .then((rec) => {
        setIframeUrl(reportExportContentUrl(rec.export_id));
        setStatus("ready");
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : String(err));
        setStatus("errored");
      });
  }, [runId, latestReportId, finalized, streamStatus]);

  return { status, iframeUrl, reportId: latestReportId, error };
}
