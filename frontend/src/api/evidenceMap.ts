/**
 * 按假设纵切的证据链视图 - GET /api/hypotheses/{session_id}/evidence-map
 * (app/api/routes_hypotheses.py → reasoning/hypothesis_evidence_map.py).
 *
 * 契约与 故障可解释性证据链.md §2.1 一致; 报告 hypothesis_evidence_matrix
 * 小节共用同一后端口径。
 */
import { apiGet } from "./client";

export interface EvidenceCardSummary {
  band?: [number, number];
  band_role?: string;
  /** kind 为 C 层确定性语义分类 (member_line_* / ring_line_degenerate /
   *  geo_fingerprint / combo_tone / carrier_family / other), 供上色与本卡解读。 */
  matched_peaks?: { hz: number; ref: string; kind?: string; err?: number }[];
  families?: {
    name: string | null;
    completeness: number;
    shape: string | null;
    kind?: string;
    /** np_impulse=离散冲击形态 / geo_decay=几何偏差形态 / irregular / single */
    reading?: string;
  }[];
  metrics?: Record<string, unknown>;
}

export interface EvidenceCard {
  evidence_id: string;
  evidence_type: string;
  method: string;
  confidence_hint: number | null;
  created_at: string | null;
  edge_weight: number | null;
  edge_rationale: string;
  summary: EvidenceCardSummary;
  quality_flags: string[];
}

export interface HypothesisBadge {
  key: string;
  value: unknown;
}

export interface HypothesisEvidenceEntry {
  hypothesis_id: string;
  name: string;
  description: string | null;
  current_score: number;
  confidence_level: string;
  prior: number;
  status: string;
  badges: HypothesisBadge[];
  breakdown: Partial<
    Record<
      | "prior"
      | "support_sum"
      | "contradiction_penalty"
      | "missing_penalty"
      | "consistency_bonus"
      | "deterministic_score"
      | "llm_delta",
      number
    >
  >;
  supporting: EvidenceCard[];
  contradicting: EvidenceCard[];
}

export interface EvidenceMap {
  session_id: string;
  hypotheses: HypothesisEvidenceEntry[];
}

export async function getEvidenceMap(sessionId: string, language: "zh" | "en" = "zh"): Promise<EvidenceMap> {
  return apiGet<EvidenceMap>(
    `/api/hypotheses/${encodeURIComponent(sessionId)}/evidence-map?language=${language}`,
  );
}
