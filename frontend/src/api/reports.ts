/**
 * /api/report-exports/* — 导出 + 取内容.
 *
 * 当前后端 POST 端点路径有"用 report_id 触发 export, 用 export_id 取内容"两条不同语义,
 * 这里封装到一致的 TS 接口里.
 */
import { apiPostJson } from "./client";

export interface ReportExportRecord {
  export_id: string;
  report_id: string;
  format: "markdown" | "html" | "pdf" | "docx" | "json";
  file_uri: string;
  file_size_bytes: number | null;
  content_type: string;
  created_at: string;
  warnings: string[];
}

export interface ExportOptions {
  format?: "markdown" | "html" | "pdf" | "docx" | "json";
  include_citations?: boolean;
  include_appendix?: boolean;
}

/** POST /api/report-exports/{report_id}/export — 触发渲染并落盘. */
export async function exportReport(
  reportId: string,
  opts: ExportOptions = {},
): Promise<ReportExportRecord> {
  const payload = {
    report_id: reportId,
    format: opts.format ?? "html",
    include_citations: opts.include_citations ?? true,
    include_appendix: opts.include_appendix ?? true,
  };
  return apiPostJson<ReportExportRecord>(
    `/api/report-exports/${encodeURIComponent(reportId)}/export`,
    payload,
  );
}

/** GET endpoint 的 URL 拼装 (iframe src 用; 不发请求, 让浏览器自己 fetch). */
export function reportExportContentUrl(exportId: string): string {
  return `/api/report-exports/${encodeURIComponent(exportId)}/content`;
}
