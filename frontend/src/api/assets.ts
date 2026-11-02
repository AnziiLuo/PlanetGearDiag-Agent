/** GET /api/assets — 列资产 (前端"齿轮配置·历史参数"下拉用) + POST 创建 + PATCH 局部更新 gear_config. */
import { apiGet, apiPostJson } from "./client";
import type { AssetResponse, AssetCreatePayload, GearConfig } from "./types";

export async function listAssets(limit = 50): Promise<AssetResponse[]> {
  return apiGet<AssetResponse[]>(`/api/assets?limit=${limit}`);
}

export async function getAsset(assetId: string): Promise<AssetResponse> {
  return apiGet<AssetResponse>(`/api/assets/${encodeURIComponent(assetId)}`);
}

export async function createAsset(
  payload: AssetCreatePayload,
): Promise<AssetResponse> {
  return apiPostJson<AssetResponse>("/api/assets", payload);
}

/**
 * PATCH /api/assets/{id}/gear-config — 部分更新 (shallow merge).
 *
 * 用途: reuse 模式下选了 nominal_speed 缺失的历史 asset 时, 信号上传时把转速回填.
 * 只传需要更新的字段; 没传的字段保留原值. 后端按 exclude_none=True 取字段做 merge.
 */
export async function patchAssetGearConfig(
  assetId: string,
  gearConfigPatch: Partial<GearConfig>,
): Promise<AssetResponse> {
  // 用 fetch 直发 PATCH (api/client.ts 目前只有 GET/POST)
  const url = `/api/assets/${encodeURIComponent(assetId)}/gear-config`;
  const res = await fetch(url, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ gear_config: gearConfigPatch }),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`[${res.status}] ${detail} (${url})`);
  }
  return (await res.json()) as AssetResponse;
}
