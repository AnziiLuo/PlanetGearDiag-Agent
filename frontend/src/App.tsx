/**
 * 应用根组件.
 *
 * 状态架构:
 * - currentRunId ↔ window.location.hash 双向同步: 刷新可恢复, 用户可分享链接
 * - useAgenticStream 提升到这一层, 把 messages 给 ChatPanel, status 给 Sidebar
 *   (status 决定按钮态: idle/streaming/done/errored, 见 Sidebar 三态按钮)
 * - "开始新诊断" = 清 runId (写 hash="") = 回到输入态
 * - 启动时 verify hash 里的 runId 在后端是否存在, 无效就清掉, 避免脏 hash
 *   导致后续 stop/SSE 接到 404.
 */
import { useCallback, useEffect, useState } from "react";
import { Sidebar } from "@/components/Sidebar";
import { ChatPanel } from "@/components/ChatPanel";
import { AnalysisColumn } from "@/components/analysis/AnalysisColumn";
import { useAgenticStream } from "@/runtime/useAgenticStream";
import { useReportAutoExport } from "@/runtime/useReportAutoExport";
import { getAgenticRun } from "@/api/agentic";
import { useLanguage } from "@/i18n";
import {
  onHashChange,
  readRunIdFromHash,
  writeRunIdToHash,
} from "@/lib/urlHash";

export function App() {
  const { setLocked, restoreLanguage } = useLanguage();
  // 启动时从 URL hash 恢复; 刷新页面回到当前 run.
  const [currentRunId, setCurrentRunIdState] = useState<string | null>(() =>
    readRunIdFromHash(),
  );

  // 集中改 runId 的入口: state + hash 同步写
  const setCurrentRunId = useCallback((runId: string | null) => {
    setCurrentRunIdState(runId);
    writeRunIdToHash(runId);
  }, []);

  // 监听用户手动改地址栏 / 浏览器 back-forward
  useEffect(() => {
    const off = onHashChange((next) => setCurrentRunIdState(next));
    return off;
  }, []);

  useEffect(() => {
    setLocked(Boolean(currentRunId));
    if (!currentRunId) return;
    let active = true;
    getAgenticRun(currentRunId).then((run) => {
      if (active) restoreLanguage(run.report_language === "en" ? "en" : "zh");
    }).catch(() => { /* Existing run verification handles invalid IDs. */ });
    return () => { active = false; };
  }, [currentRunId]);

  // 启动 verify: hash 里的 runId 不在后端时清掉. 避免脏 hash 把后续 stop / SSE
  // 全部 404. 只在挂载时跑一次; 用户 onStart 拿到的 runId 必然新鲜不需要 verify.
  useEffect(() => {
    const initial = readRunIdFromHash();
    if (!initial) return;
    let cancelled = false;
    getAgenticRun(initial).catch(() => {
      if (cancelled) return;
      console.warn(
        `URL hash 里的 run_id ${initial} 在后端不存在, 自动清掉回到输入态.`,
      );
      setCurrentRunIdState(null);
      writeRunIdToHash(null);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // 全局唯一的 SSE 流, 数据给 ChatPanel, 状态给 Sidebar
  const stream = useAgenticStream(currentRunId);
  // finalize 后自动 export HTML, ChatPanel 右侧 iframe 渲染
  const reportExport = useReportAutoExport(
    currentRunId,
    stream.messages,
    stream.status,
  );

  return (
    <div className="flex h-screen overflow-hidden bg-paper text-ink">
      <Sidebar
        currentRunId={currentRunId}
        streamStatus={stream.status}
        onStart={({ agent_run_id }) => setCurrentRunId(agent_run_id)}
        onReset={() => setCurrentRunId(null)}
        reportExportStatus={reportExport.status}
        reportIframeUrl={reportExport.iframeUrl}
        reportError={reportExport.error}
      />
      <main className="flex-1 overflow-hidden min-w-[420px]">
        <ChatPanel
          runId={currentRunId}
          messages={stream.messages}
          status={stream.status}
          errorEvent={stream.errorEvent}
        />
      </main>
      {/* 右栏: 候选假设 + 频谱观测 (前端修改建议.md §四; 冷绿凹槽, 独立滚动) */}
      <AnalysisColumn runId={currentRunId} streamStatus={stream.status} />
    </div>
  );
}
