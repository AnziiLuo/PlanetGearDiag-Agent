/** TanStack Query hook - 按 asset 拉信号列表. assetId 为空时不发请求. */
import { useQuery } from "@tanstack/react-query";
import { listSignalsByAsset } from "@/api/signals";

export function useSignalsByAsset(assetId: string | null | undefined) {
  return useQuery({
    queryKey: ["signals", assetId],
    queryFn: () => listSignalsByAsset(assetId as string),
    enabled: !!assetId,
    staleTime: 60_000,
  });
}
