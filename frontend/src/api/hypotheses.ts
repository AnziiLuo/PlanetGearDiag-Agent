/**
 * 假设榜数据 - GET /api/hypotheses/{session_id} (app/api/routes_hypotheses.py).
 * streaming 期间由组件层 refetchInterval 轮询。
 */
import { apiGet } from "./client";

export interface HypothesisRecord {
  hypothesis_id: string;
  session_id: string;
  name: string;
  description: string | null;
  prior: number;
  current_score: number;
  confidence_level: "very_low" | "low" | "medium" | "high" | string;
  supporting_evidence_ids: string[] | null;
  contradicting_evidence_ids: string[] | null;
  status: string;
}

export async function listHypotheses(sessionId: string, language: "zh" | "en" = "zh"): Promise<HypothesisRecord[]> {
  const res = await apiGet<{ hypotheses: HypothesisRecord[] }>(
    `/api/hypotheses/${encodeURIComponent(sessionId)}?language=${language}`,
  );
  return res.hypotheses ?? [];
}
