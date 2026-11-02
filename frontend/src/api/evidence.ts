/**
 * 证据数据源 - GET /api/evidence/{session_id} (app/api/routes_evidence.py).
 * 整 session 一次拉取, EvidenceChip 共享缓存 (staleTime 30s)。
 */
import { apiGet } from "./client";

export interface EvidenceRecord {
  evidence_id: string;
  session_id: string;
  evidence_type: string;
  method: string;
  confidence_hint: number;
  observed: Record<string, unknown>;
  supports: { hypothesis: string; support_strength: number }[];
  does_not_prove: string[];
  limitations: string[];
  [extra: string]: unknown;
}

export async function listEvidence(sessionId: string): Promise<EvidenceRecord[]> {
  const res = await apiGet<{ evidence: EvidenceRecord[] }>(
    `/api/evidence/${encodeURIComponent(sessionId)}`,
  );
  return res.evidence ?? [];
}
