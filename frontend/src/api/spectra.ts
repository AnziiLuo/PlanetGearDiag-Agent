/**
 * 频谱观测面板数据源.
 * - GET /api/spectra/session/{session_id} : 可渲染谱清单 (后端已按判别价值排序)
 * - GET /api/spectra/{tool_call_id}       : 裁剪 + 保峰降采样的谱段
 * - GET /api/context/{session_id}/reference : 理论频率网格 (GMF / sideband_candidates)
 */
import { apiGet } from "./client";

export interface SpectrumSource {
  tool_call_id: string;
  skill: string;
  size_bytes: number;
  preferred_rank: number;
}

export interface SpectrumSlice {
  tool_call_id: string;
  x_min_hz: number;
  x_max_hz: number;
  frequency_resolution_hz: number;
  point_count: number;
  downsampled: boolean;
  frequencies: number[];
  amplitudes: number[];
}

export interface SidebandCandidate {
  name: string;
  value_hz: number;
  reliability: string;
}

export interface TheoreticalReference {
  reference_id: string;
  reliability: string;
  mesh_frequency: { value_hz: number; harmonics_hz: number[] };
  sideband_candidates: SidebandCandidate[];
  [extra: string]: unknown;
}

export async function listSessionSpectra(sessionId: string): Promise<SpectrumSource[]> {
  const res = await apiGet<{ spectra: SpectrumSource[] }>(
    `/api/spectra/session/${encodeURIComponent(sessionId)}`,
  );
  return res.spectra ?? [];
}

export async function readSpectrum(
  toolCallId: string,
  params: { x_min_hz?: number; x_max_hz?: number; max_points?: number } = {},
): Promise<SpectrumSlice> {
  const q = new URLSearchParams();
  if (params.x_min_hz != null) q.set("x_min_hz", String(params.x_min_hz));
  if (params.x_max_hz != null) q.set("x_max_hz", String(params.x_max_hz));
  if (params.max_points != null) q.set("max_points", String(params.max_points));
  const suffix = q.toString() ? `?${q.toString()}` : "";
  return apiGet<SpectrumSlice>(`/api/spectra/${encodeURIComponent(toolCallId)}${suffix}`);
}

export async function getReference(sessionId: string): Promise<TheoreticalReference> {
  return apiGet<TheoreticalReference>(
    `/api/context/${encodeURIComponent(sessionId)}/reference`,
  );
}
