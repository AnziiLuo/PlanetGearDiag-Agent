/**
 * 监听 chat messages 流, 发现 `report_draft` 类型时自动 POST html export,
 * 拿到 export_id 给 ChatPanel iframe 嵌入显示.
 *
 * 设计:
 * - 取**最新**一条 report_draft (LLM 可能调多次 generate_report — draft / final),
 *   每次新 report_id 都重新 export
 * - export 失败不致命, 只 console.warn; UI 显示"报告生成失败, 可手动 POST 重试"
 * - 同一 report_id 不重复 export (用 ref 缓存最后处理的 id)
 */
import { useEffect, useRef, useState } from "react";
import { exportReport } from "@/api/reports";
import type { AgentMessage } from "@/api/types";

interface ParsedReportDraft {
  report_id?: string;
}

export interface ReportExportState {
  /** 当前可展示的 export_id; iframe src 用 reportExportContentUrl(this) */
  exportId: string | null;
  /** 当前关联的 report_id (display only) */
  reportId: string | null;
  loading: boolean;
  error: string | null;
}

export function useReportExport(
  messages: AgentMessage[],
): ReportExportState {
  const [state, setState] = useState<ReportExportState>({
    exportId: null,
    reportId: null,
    loading: false,
    error: null,
  });
  const lastReportIdRef = useRef<string | null>(null);

  useEffect(() => {
    // 找最新一条 report_draft (按数组顺序, 最后出现的就是最新的)
    let latestReportId: string | null = null;
    for (let i = messages.length - 1; i >= 0; i--) {
      const m = messages[i];
      if (m.message_type === "report_draft") {
        const parsed = m.parsed as ParsedReportDraft;
        if (parsed.report_id) {
          latestReportId = parsed.report_id;
          break;
        }
      }
    }
    if (!latestReportId) return;
    if (latestReportId === lastReportIdRef.current) return; // 已经 export 过
    lastReportIdRef.current = latestReportId;

    const targetId = latestReportId;
    setState((s) => ({ ...s, loading: true, error: null, reportId: targetId }));
    exportReport(targetId, { format: "html" })
      .then((rec) => {
        setState({
          exportId: rec.export_id,
          reportId: targetId,
          loading: false,
          error: null,
        });
      })
      .catch((e) => {
        console.warn("report export failed:", e);
        setState({
          exportId: null,
          reportId: targetId,
          loading: false,
          error: e instanceof Error ? e.message : String(e),
        });
      });
  }, [messages]);

  return state;
}
