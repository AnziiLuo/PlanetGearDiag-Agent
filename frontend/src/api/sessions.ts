/** /api/diagnosis/* — start / list / goal-history. */
import { apiGet, apiPostJson } from "./client";
import type { DiagnosticSessionResponse, SessionCreatePayload } from "./types";

export async function listSessions(opts?: {
  limit?: number;
  assetId?: string;
}): Promise<DiagnosticSessionResponse[]> {
  const params = new URLSearchParams();
  if (opts?.limit != null) params.set("limit", String(opts.limit));
  if (opts?.assetId) params.set("asset_id", opts.assetId);
  const qs = params.toString();
  return apiGet<DiagnosticSessionResponse[]>(
    `/api/diagnosis/sessions${qs ? "?" + qs : ""}`,
  );
}

export async function listGoalHistory(limit = 20): Promise<string[]> {
  return apiGet<string[]>(`/api/diagnosis/goal-history?limit=${limit}`);
}

export async function getSession(
  sessionId: string,
): Promise<DiagnosticSessionResponse> {
  return apiGet<DiagnosticSessionResponse>(
    `/api/diagnosis/sessions/${encodeURIComponent(sessionId)}`,
  );
}

export async function startSession(
  payload: SessionCreatePayload,
): Promise<DiagnosticSessionResponse> {
  return apiPostJson<DiagnosticSessionResponse>(
    "/api/diagnosis/start",
    payload,
  );
}
