/**
 * SSE EventSource 包装。
 *
 * 接 /api/agentic-runs/{id}/events:
 * - event: message  → 一条 RawAgentMessage (JSON)
 * - event: done     → 收尾, 关闭连接
 * - event: ping     → sse-starlette 心跳, 浏览器自动消费, 不暴露
 *
 * 重连策略: 后端 SSE handler 每次连进来都会先 dump 现有 messages, 所以浏览器 reconnect 时
 * 会重复收到早期消息. 调用方需要按 agent_message_id 去重 (see useAgenticStream).
 */
import type { RawAgentMessage } from "./types";

export interface SseHandlers {
  onMessage: (msg: RawAgentMessage) => void;
  onDone?: (info: { status: string; agent_run_id: string }) => void;
  /**
   * SSE 出错回调。
   * - `closed=true`: EventSource readyState=CLOSED, 浏览器不会自动重连 (HTTP 404/403/连不上).
   *   调用方应切 status='errored' / 清 hash.
   * - `closed=false`: readyState=CONNECTING, 浏览器在自动重连 (网络抖动 / 后端重启).
   *   调用方只需展示"重连中"提示, 不切状态.
   */
  onError?: (event: Event, closed: boolean) => void;
}

export interface SseSubscription {
  close: () => void;
}

export function openAgenticEvents(
  runId: string,
  handlers: SseHandlers,
): SseSubscription {
  const url = `/api/agentic-runs/${encodeURIComponent(runId)}/events`;
  // EventSource 浏览器自带, 不需要装库
  const es = new EventSource(url, { withCredentials: false });

  es.addEventListener("message", (e) => {
    try {
      const data = JSON.parse((e as MessageEvent).data) as RawAgentMessage;
      handlers.onMessage(data);
    } catch (err) {
      console.warn("SSE parse error:", err, (e as MessageEvent).data);
    }
  });

  es.addEventListener("done", (e) => {
    try {
      const data = JSON.parse((e as MessageEvent).data) as {
        status: string;
        agent_run_id: string;
      };
      handlers.onDone?.(data);
    } catch {
      handlers.onDone?.({ status: "completed", agent_run_id: runId });
    }
    es.close();
  });

  es.onerror = (e) => {
    // readyState: 0=CONNECTING (重连中), 1=OPEN (本不应来 onerror), 2=CLOSED (永久断, 不会自动重连)
    const closed = es.readyState === EventSource.CLOSED;
    handlers.onError?.(e, closed);
  };

  return { close: () => es.close() };
}
