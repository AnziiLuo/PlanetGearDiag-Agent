/**
 * SSE 流接 React state hook。
 *
 * 关键设计:
 * 1. 进流时后端先 dump 现有 messages, 我们用 agent_message_id 去重, 保证刷新/重连不重复显示
 * 2. content 字符串懒解析: 在 reducer 里 JSON.parse 一次, 后续组件直接拿 parsed 对象
 * 3. status 状态机: idle → streaming → done / stopped / errored
 * 4. useEffect cleanup 强保证 EventSource.close, 防 React 18 严格模式两次 mount 泄漏
 *
 * 不依赖 @assistant-ui/react Runtime — 自己管 message[] state 更简单可控。
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { openAgenticEvents, type SseSubscription } from "@/api/sse";
import type { AgentMessage, ParsedMessageContent, RawAgentMessage } from "@/api/types";

export type StreamStatus = "idle" | "streaming" | "done" | "errored";

function parseContent(raw: string): ParsedMessageContent {
  try {
    return JSON.parse(raw) as ParsedMessageContent;
  } catch {
    return { thought: raw };
  }
}

function toAgentMessage(raw: RawAgentMessage): AgentMessage {
  return {
    agent_message_id: raw.agent_message_id,
    step_index: raw.step_index,
    message_type: raw.message_type,
    created_at: raw.created_at,
    parsed: parseContent(raw.content),
  };
}

export interface UseAgenticStreamResult {
  messages: AgentMessage[];
  status: StreamStatus;
  errorEvent: Event | null;
  close: () => void;
}

/**
 * @param runId  null 时不订阅, 用于"还没创建 run"场景
 */
export function useAgenticStream(runId: string | null): UseAgenticStreamResult {
  const [messages, setMessages] = useState<AgentMessage[]>([]);
  const [status, setStatus] = useState<StreamStatus>("idle");
  const [errorEvent, setErrorEvent] = useState<Event | null>(null);
  const subRef = useRef<SseSubscription | null>(null);
  const seenIds = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (!runId) {
      setMessages([]);
      setStatus("idle");
      seenIds.current.clear();
      return;
    }
    setMessages([]);
    seenIds.current.clear();
    setStatus("streaming");
    setErrorEvent(null);

    const sub = openAgenticEvents(runId, {
      onMessage: (raw) => {
        // 去重: 后端重连 dump existing messages + future events 可能重叠
        if (seenIds.current.has(raw.agent_message_id)) return;
        seenIds.current.add(raw.agent_message_id);
        setMessages((prev) => [...prev, toAgentMessage(raw)]);
      },
      onDone: () => setStatus("done"),
      onError: (e, closed) => {
        setErrorEvent(e);
        // closed=true 表示 EventSource 已 CLOSED (HTTP 404/403 / 后端 endpoint 不存在),
        // 浏览器不会自动重连, 切到 errored 让 UI 切到完成态. 否则是临时抖动, 让浏览器自愈.
        if (closed) setStatus("errored");
      },
    });
    subRef.current = sub;
    return () => {
      sub.close();
      subRef.current = null;
    };
  }, [runId]);

  const close = useCallback(() => {
    subRef.current?.close();
    subRef.current = null;
    setStatus("done");
  }, []);

  return useMemo(
    () => ({ messages, status, errorEvent, close }),
    [messages, status, errorEvent, close],
  );
}
