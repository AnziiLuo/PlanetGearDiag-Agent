/**
 * 左侧 Sidebar - 统一管理齿轮/信号/目标三块配置, 一键启动诊断 + 三态按钮.
 *
 * 按钮状态机 (按 streamStatus + currentRunId 推导):
 * - idle  (无 runId): "▶ 开始诊断" 可用; "■ 停止" 禁用
 * - streaming (runId + streaming): "⏳ 诊断进行中" 禁用; "■ 停止" 可用
 * - done  (runId + done): "↻ 开始新诊断" 可用 (点击清 hash 回输入态); "■ 停止" 禁用
 * - errored (runId + errored): 同 done 态 (允许用户开新 run)
 *
 * 防误启动: 即使按钮被绕过 (例如用户改 URL hash 删 runId 又点开始), handleStart
 * 内部再校验一次 streamStatus, 不允许在 streaming 时启动新 run.
 */
import { useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { GearConfigSection } from "./GearConfigSection";
import { SignalSourceSection } from "./SignalSourceSection";
import { GoalSection } from "./GoalSection";
import type { GearSelection, SignalSelection } from "./sidebar-types";
import { runStartSequence } from "@/lib/startSequence";
import { getAgenticRun, stopAgenticRun } from "@/api/agentic";
import type { StreamStatus } from "@/runtime/useAgenticStream";
import type { ReportExportStatus } from "@/runtime/useReportAutoExport";
import { useAssets } from "@/hooks/useAssets";
import { useGoalHistory } from "@/hooks/useGoalHistory";
import { useSignalsByAsset } from "@/hooks/useSignals";
import { PlanetGearMark } from "@/components/marks/PlanetGearMark";
import { useLanguage } from "@/i18n";
import {
  CheckIcon,
  DocumentIcon,
  HourglassIcon,
  PlayIcon,
  RefreshIcon,
  StopIcon,
  TriangleAlertIcon,
} from "@/components/marks/icons";

interface Props {
  currentRunId: string | null;
  streamStatus: StreamStatus;
  onStart: (info: { agent_run_id: string; session_id: string }) => void;
  onReset: () => void;
  reportExportStatus: ReportExportStatus;
  reportIframeUrl: string | null;
  reportError: string | null;
}

export function Sidebar({
  currentRunId,
  streamStatus,
  onStart,
  onReset,
  reportExportStatus,
  reportIframeUrl,
  reportError,
}: Props) {
  const [gear, setGear] = useState<GearSelection>({
    mode: "reuse",
    assetId: null,
  });
  const [signal, setSignal] = useState<SignalSelection>({
    mode: "reuse",
    signalId: null,
  });
  const [goal, setGoal] = useState("");
  const { language, setLanguage, locked, t } = useLanguage();
  const [starting, setStarting] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filterAssetId = gear.mode === "reuse" ? gear.assetId : null;
  useAssets();
  useGoalHistory();
  useSignalsByAsset(filterAssetId);

  const queryClient = useQueryClient();
  const savedRun = useQuery({
    queryKey: ["agentic-run-language", currentRunId],
    queryFn: () => getAgenticRun(currentRunId!),
    enabled: Boolean(currentRunId),
  });
  const selectedLanguage = currentRunId ? savedRun.data?.report_language ?? language : language;

  const phase: "idle" | "streaming" | "finished" = !currentRunId
    ? "idle"
    : streamStatus === "streaming"
      ? "streaming"
      : "finished";

  const handleStart = async () => {
    if (phase === "streaming") {
      setError(
        (language === "en" ? "A diagnosis is already running (run=" : "当前有诊断正在进行 (run=") +
          currentRunId +
          (language === "en" ? "). Stop it or wait for completion before starting another." : "), 请先停止或等完成后再开启新诊断."),
      );
      return;
    }
    setError(null);
    setStarting(true);
    try {
      const result = await runStartSequence({ gear, signal, goal, reportLanguage: language });
      queryClient.invalidateQueries({ queryKey: ["assets"] });
      queryClient.invalidateQueries({ queryKey: ["signals"] });
      queryClient.invalidateQueries({ queryKey: ["goal-history"] });
      onStart({
        agent_run_id: result.agent_run_id,
        session_id: result.session_id,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setStarting(false);
    }
  };

  const handleStop = async () => {
    if (!currentRunId) return;
    setStopping(true);
    try {
      await stopAgenticRun(currentRunId);
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      if (msg.startsWith("[404]")) {
        setError(null);
        onReset();
      } else {
        setError(msg);
      }
    } finally {
      setStopping(false);
    }
  };

  // 主按钮: icon + 文案
  const startIcon: ReactNode = starting ? (
    <HourglassIcon />
  ) : phase === "streaming" ? (
    <HourglassIcon />
  ) : phase === "finished" ? (
    <RefreshIcon />
  ) : (
    <PlayIcon />
  );
  const startLabel = starting
    ? t("启动中")
    : phase === "streaming"
      ? t("诊断进行中")
      : phase === "finished"
        ? t("开始新诊断")
        : t("开始诊断");
  const startDisabled = starting || phase === "streaming";
  const startOnClick =
    phase === "finished"
      ? () => {
          setError(null);
          onReset();
        }
      : handleStart;
  const startCls =
    phase === "finished"
      ? "w-full bg-transparent border border-rule-strong text-ink py-2.5 font-mono text-[11px] tracking-caps uppercase hover:bg-paper-deep disabled:opacity-40 disabled:cursor-not-allowed transition flex items-center justify-center gap-2"
      : "w-full bg-ink text-paper py-2.5 font-mono text-[11px] tracking-caps uppercase hover:bg-ink-700 disabled:bg-ink-300 disabled:cursor-not-allowed transition flex items-center justify-center gap-2";

  return (
    <aside className="w-80 shrink-0 border-r border-rule bg-well-warm overflow-y-auto p-5 space-y-5 relative">
      <header className="space-y-2">
        <div className="flex items-center gap-3">
          <PlanetGearMark size={32} strokeWidth={1.4} />
          <div>
            <h1 className="font-display text-[22px] text-ink leading-none">
              PlanetGearDiag
            </h1>
            <div className="font-mono text-[9px] tracking-caps uppercase text-ink-400 mt-1">
              VIBRATION ATLAS · v0.1
            </div>
          </div>
        </div>
        <div className="rule-double border-0 border-t" />
        <label htmlFor="interface-language" className="block text-[11px] font-medium text-ink">
          {t("诊断语言")}
        </label>
        <select id="interface-language" data-testid="interface-language" aria-label={t("诊断语言")} value={selectedLanguage} disabled={locked || starting}
          onChange={(event) => {
            setError(null);
            setLanguage(event.target.value === "en" ? "en" : "zh");
          }}
          className="w-full border border-rule bg-paper px-2 py-2 text-[12px] text-ink disabled:opacity-50">
          <option value="zh">中文</option><option value="en">English</option>
        </select>
        <p className="text-[10px] leading-relaxed text-ink-400">{t("页面、分析记录和报告使用所选语言；开始后锁定。历史记录保持原文。")}</p>
      </header>

      {phase !== "finished" && (
        <>
          <GearConfigSection value={gear} onChange={setGear} />
          <SignalSourceSection
            value={signal}
            onChange={setSignal}
            filterAssetId={filterAssetId}
          />
          <GoalSection value={goal} onChange={setGoal} />
        </>
      )}

      {phase === "finished" && (
        <div className="border-l-2 border-ink bg-paper-deep px-3 py-2.5">
          <div className="flex items-center gap-2 text-ink mb-1">
            <CheckIcon size={14} />
            <span className="font-mono text-[10px] tracking-caps uppercase font-medium">
              DIAGNOSIS COMPLETED
            </span>
          </div>
          <div className="text-[11px] text-ink-700">
            {t("本次诊断已结束. 点下方按钮重新输入配置启动下一次.")}
            <div className="mt-1 text-ink-400">
              {t("诊断语言")}: {selectedLanguage === "en" ? "English" : "中文"}
            </div>
          </div>
        </div>
      )}

      {phase === "finished" && reportExportStatus !== "idle" && (
        <ReportButton
          status={reportExportStatus}
          url={reportIframeUrl}
          error={reportError}
        />
      )}

      {error && (
        <div className="border-l-2 border-flag bg-flag/5 px-3 py-2 flex items-start gap-2">
          <span className="text-flag mt-0.5 shrink-0">
            <TriangleAlertIcon />
          </span>
          <div className="text-[11px] text-flag leading-snug">{error}</div>
        </div>
      )}

      <div className="space-y-2 pt-2">
        <button
          onClick={startOnClick}
          disabled={startDisabled}
          className={startCls}
        >
          <span>{startIcon}</span>
          {startLabel}
        </button>
        <button
          onClick={handleStop}
          disabled={phase !== "streaming" || stopping}
          className="w-full bg-transparent border border-rule-strong text-ink py-2.5 font-mono text-[11px] tracking-caps uppercase hover:bg-paper-deep disabled:opacity-40 disabled:cursor-not-allowed transition flex items-center justify-center gap-2"
        >
          <StopIcon size={12} />
          {stopping ? t("停止中") : t("停止")}
        </button>
      </div>

      {currentRunId && (
        <div className="pt-3 rule-h border-0 border-t space-y-0.5">
          <div className="font-mono text-[9px] tracking-caps uppercase text-ink-400">
            RUN_ID
          </div>
          <code className="font-mono text-[10px] text-ink break-all">
            {currentRunId}
          </code>
        </div>
      )}

      <div
        className="pointer-events-none absolute -bottom-8 -right-8 select-none"
        aria-hidden="true"
      >
        <PlanetGearMark size={180} opacity={0.05} strokeWidth={1} />
      </div>
    </aside>
  );
}

interface ReportButtonProps {
  status: ReportExportStatus;
  url: string | null;
  error: string | null;
}

function ReportButton({ status, url, error }: ReportButtonProps) {
  const { t } = useLanguage();
  if (status === "exporting") {
    return (
      <button
        disabled
        className="w-full bg-paper-deep border border-rule text-ink-400 py-2.5 font-mono text-[11px] tracking-caps uppercase cursor-not-allowed flex items-center justify-center gap-2"
      >
        <HourglassIcon />
        {t("报告渲染中")}
      </button>
    );
  }
  if (status === "errored") {
    return (
      <div className="border-l-2 border-flag bg-flag/5 px-3 py-2">
        <div className="flex items-center gap-2 text-flag mb-1">
          <TriangleAlertIcon />
          <span className="font-mono text-[10px] tracking-caps uppercase font-medium">
            REPORT EXPORT FAILED
          </span>
        </div>
        <div className="text-[11px] text-flag break-all">{error ?? t("未知错误")}</div>
      </div>
    );
  }
  if (status === "ready" && url) {
    return (
      <button
        onClick={() => window.open(url, "_blank", "noopener,noreferrer")}
        className="w-full bg-flag text-paper py-2.5 font-mono text-[11px] tracking-caps uppercase hover:bg-flag/90 transition flex items-center justify-center gap-2 shadow-card"
      >
        <DocumentIcon />
        {t("打开报告")}
      </button>
    );
  }
  return null;
}
