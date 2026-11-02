/** TanStack Query hook - 拉 distinct user_goal 历史. */
import { useQuery } from "@tanstack/react-query";
import { listGoalHistory } from "@/api/sessions";

export function useGoalHistory(limit = 20) {
  return useQuery({
    queryKey: ["goal-history", limit],
    queryFn: () => listGoalHistory(limit),
    staleTime: 60_000,
  });
}
