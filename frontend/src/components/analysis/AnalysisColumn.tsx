/**
 * 右栏分析列 — 冷绿凹槽 (well.cool), 候选假设 + 频谱观测常驻.
 *
 * session_id 由 runId 反查 (GET /api/agentic-runs/{id}); 无 run 时整列进入待命态.
 * 选中假设的状态放在这一层, 供两个面板联动 (点榜 → 谱叠加).
 */
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { getAgenticRun } from "@/api/agentic";
import type { StreamStatus } from "@/runtime/useAgenticStream";
import { EvidenceChainPanel } from "./EvidenceChainPanel";
import { HypothesisPanel } from "./HypothesisPanel";
import { SpectrumPanel } from "./SpectrumPanel";
import { useScoreReplay } from "./useScoreReplay";
import { useLanguage } from "@/i18n";

interface Props {
  runId: string | null;
  streamStatus: StreamStatus;
}

export function AnalysisColumn({ runId, streamStatus }: Props) {
  const { language } = useLanguage();
  const [selectedHyp, setSelectedHyp] = useState<string | null>(null);

  const run = useQuery({
    queryKey: ["agentic-run", runId],
    queryFn: () => getAgenticRun(runId as string),
    enabled: runId != null,
    // 自愈: 后端重启期间失败的查询会停在错误态, 数据缺失时低频重试直到拿到
    refetchInterval: (query) => (query.state.data ? false : 5000),
  });
  const sessionId = run.data?.session_id ?? null;
  const streaming = streamStatus === "streaming";

  // 方案 A 回放: streaming 期录制分数帧; 诊断结束且 ≥2 帧时在候选假设标题行注入回放按钮
  const replay = useScoreReplay(runId);
  const canReplay = !streaming && replay.frameCount >= 2;
  const replayButton = canReplay ? (
    <button
      onClick={replay.playing ? replay.stop : replay.play}
      className={`font-mono text-[10px] tracking-caps uppercase px-2 py-0.5 border transition ${
        replay.playing
          ? "border-agent text-agent"
          : "border-rule-strong text-ink hover:bg-paper-deep"
      }`}
      title={language === "en" ? "Replay hypothesis scores (visual animation only; no data changes)" : "重演本次诊断的假设分数演化 (纯视图动画, 不影响任何数据)"}
    >
      {replay.playing
        ? `■ ${language === "en" ? "Stop" : "停止"} ${(replay.playIndex ?? 0) + 1}/${replay.frameCount}`
        : (language === "en" ? "Replay ▷" : "回放 ▷")}
    </button>
  ) : null;

  return (
    <aside className="w-[470px] shrink-0 overflow-y-auto bg-well-cool border-l border-flag-soft p-3 pb-5">
      <HypothesisPanel
        sessionId={sessionId}
        streaming={streaming}
        selected={selectedHyp}
        onSelect={(name) => setSelectedHyp((cur) => (cur === name ? null : name))}
        onSample={streaming ? replay.record : undefined}
        replayFrame={replay.currentFrame}
        headerExtra={replayButton}
      />
      <SpectrumPanel
        sessionId={sessionId}
        streaming={streaming}
        selectedHypothesis={selectedHyp}
      />
      <EvidenceChainPanel
        sessionId={sessionId}
        streaming={streaming}
        selectedHypothesis={selectedHyp}
      />
    </aside>
  );
}
