/**
 * useScoreReplay — 方案 A 分数轨迹录制 + 回放 (纯前端, 前端修改建议 §五).
 *
 * 录制: streaming 期 HypothesisPanel 每次轮询到新分数时调 record() —— 帧去重后
 *       存内存 + localStorage (按 runId 键控, 刷新可恢复; 只覆盖"看着跑完"的 run)。
 * 回放: play() 后按帧驱动面板重演分数演化 (总时长 ~6s 自适应帧距);
 *       纯视图动画, 不发任何请求, 不触碰 controller。
 */
import { useCallback, useEffect, useRef, useState } from "react";

export interface ReplayFrame {
  t: number;
  /** [{n: name, s: score, c: confidence_level}] */
  h: { n: string; s: number; c: string }[];
}

const MAX_FRAMES = 240;
const storageKey = (runId: string) => `pgd_replay_${runId}`;

function loadFrames(runId: string | null): ReplayFrame[] {
  if (!runId) return [];
  try {
    const raw = localStorage.getItem(storageKey(runId));
    const parsed = raw ? (JSON.parse(raw) as { frames: ReplayFrame[] }) : null;
    return parsed?.frames ?? [];
  } catch {
    return [];
  }
}

export function useScoreReplay(runId: string | null) {
  const framesRef = useRef<ReplayFrame[]>([]);
  const [frameCount, setFrameCount] = useState(0);
  const [playIndex, setPlayIndex] = useState<number | null>(null); // null = 非回放
  const timerRef = useRef<number | null>(null);

  // runId 变化时载入 localStorage 的历史录制
  useEffect(() => {
    framesRef.current = loadFrames(runId);
    setFrameCount(framesRef.current.length);
    setPlayIndex(null);
    return () => {
      if (timerRef.current != null) window.clearInterval(timerRef.current);
    };
  }, [runId]);

  const record = useCallback(
    (hyps: { name: string; current_score: number; confidence_level: string }[]) => {
      if (!runId || hyps.length === 0) return;
      const frame: ReplayFrame = {
        t: Date.now(),
        h: hyps.map((x) => ({ n: x.name, s: Number(x.current_score.toFixed(4)), c: x.confidence_level })),
      };
      const frames = framesRef.current;
      const last = frames[frames.length - 1];
      // 帧去重: 分数无变化不录
      if (last && JSON.stringify(last.h) === JSON.stringify(frame.h)) return;
      frames.push(frame);
      if (frames.length > MAX_FRAMES) frames.splice(0, frames.length - MAX_FRAMES);
      setFrameCount(frames.length);
      try {
        localStorage.setItem(storageKey(runId), JSON.stringify({ frames }));
      } catch {
        /* 配额满等异常: 静默放弃持久化, 内存录制照常 */
      }
    },
    [runId],
  );

  const stop = useCallback(() => {
    if (timerRef.current != null) window.clearInterval(timerRef.current);
    timerRef.current = null;
    setPlayIndex(null);
  }, []);

  const play = useCallback(() => {
    const total = framesRef.current.length;
    if (total < 2) return;
    stop();
    // 总时长目标 ~6s, 帧距夹在 [150, 600]ms
    const interval = Math.min(600, Math.max(150, Math.round(6000 / total)));
    setPlayIndex(0);
    let i = 0;
    timerRef.current = window.setInterval(() => {
      i += 1;
      if (i >= total) {
        // 播完停在末帧片刻后回到 live
        window.setTimeout(() => setPlayIndex(null), 800);
        if (timerRef.current != null) window.clearInterval(timerRef.current);
        timerRef.current = null;
        setPlayIndex(total - 1);
        return;
      }
      setPlayIndex(i);
    }, interval);
  }, [stop]);

  const playing = playIndex != null && timerRef.current != null;
  const currentFrame = playIndex != null ? framesRef.current[playIndex] ?? null : null;

  return { record, play, stop, playing, playIndex, frameCount, currentFrame };
}
