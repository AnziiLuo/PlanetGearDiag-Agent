/** GET /api/signals?asset_id=... + POST /api/signals/upload. */
import { apiGet, apiPostForm } from "./client";
import type { NominalSpeed, SignalRecord, SignalUploadResponse } from "./types";

export async function listSignalsByAsset(
  assetId: string,
): Promise<SignalRecord[]> {
  return apiGet<SignalRecord[]>(
    `/api/signals?asset_id=${encodeURIComponent(assetId)}`,
  );
}

export async function getSignal(signalId: string): Promise<SignalRecord> {
  return apiGet<SignalRecord>(`/api/signals/${encodeURIComponent(signalId)}`);
}

export interface SignalUploadInput {
  asset_id: string;
  sampling_rate_hz: number;
  signal_unit: string;
  channel_names: string[];
  tachometer_available: boolean;
  description?: string;
  // Phase 1: 转速跟信号走. 后端把它写进 signals.metadata_json["nominal_speed"].
  nominal_speed?: NominalSpeed | null;
  file: File;
}

/** routes_upload.py POST /api/signals/upload — multipart/form-data. */
export async function uploadSignal(
  input: SignalUploadInput,
): Promise<SignalUploadResponse> {
  const form = new FormData();
  form.set("asset_id", input.asset_id);
  form.set("sampling_rate_hz", String(input.sampling_rate_hz));
  form.set("signal_unit", input.signal_unit);
  form.set("channel_names", JSON.stringify(input.channel_names));
  form.set("tachometer_available", String(input.tachometer_available));
  if (input.description) form.set("description", input.description);
  if (input.nominal_speed) {
    form.set("nominal_speed", JSON.stringify(input.nominal_speed));
  }
  form.set("file", input.file);
  return apiPostForm<SignalUploadResponse>("/api/signals/upload", form);
}
