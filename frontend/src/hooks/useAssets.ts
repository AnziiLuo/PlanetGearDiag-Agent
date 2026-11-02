/** TanStack Query hook - 拉资产列表. */
import { useQuery } from "@tanstack/react-query";
import { listAssets } from "@/api/assets";

export function useAssets(limit = 50) {
  return useQuery({
    queryKey: ["assets", limit],
    queryFn: () => listAssets(limit),
    staleTime: 60_000, // 1 分钟内不主动重拉
  });
}
