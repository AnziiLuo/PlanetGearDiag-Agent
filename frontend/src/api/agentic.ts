/**
 * /api/agentic-runs/* — PoC ReAct controller CRUD.
 *
 * SSE 流端点 /events 不在本文件 — 见 src/api/sse.ts。
 */
import { apiGet, apiPostJson } from "./client";
import type {
  AgentRunRecord,
  AgenticRunCreatePayload,
  AgenticRunSummary,
  RawAgentMessage,
} from "./types";

export async function createAgenticRun(
  payload: AgenticRunCreatePayload,
): Promise<AgentRunRecord> {
  return apiPostJson<AgentRunRecord>("/api/agentic-runs", payload);
}

export async function startAgenticRun(runId: string): Promise<AgentRunRecord> {
  return apiPostJson<AgentRunRecord>(
    `/api/agentic-runs/${encodeURIComponent(runId)}/start`,
    {},
  );
}

export async function stopAgenticRun(runId: string): Promise<AgentRunRecord> {
  return apiPostJson<AgentRunRecord>(
    `/api/agentic-runs/${encodeURIComponent(runId)}/stop`,
    {},
  );
}

export async function getAgenticRun(runId: string): Promise<AgentRunRecord> {
  return apiGet<AgentRunRecord>(
    `/api/agentic-runs/${encodeURIComponent(runId)}`,
  );
}

export async function listAgenticMessages(
  runId: string,
): Promise<RawAgentMessage[]> {
  const res = await apiGet<{ messages: RawAgentMessage[] }>(
    `/api/agentic-runs/${encodeURIComponent(runId)}/messages`,
  );
  return res.messages;
}

export async function getAgenticSummary(
  runId: string,
): Promise<AgenticRunSummary> {
  return apiGet<AgenticRunSummary>(
    `/api/agentic-runs/${encodeURIComponent(runId)}/summary`,
  );
}
