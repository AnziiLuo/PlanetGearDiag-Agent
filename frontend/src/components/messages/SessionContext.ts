/**
 * SessionIdContext — 把 session_id 下传到消息组件 (EvidenceChip 查证据用),
 * 避免 renderMessage 工厂签名扩散。ChatPanel 提供, EvidenceChip 消费。
 */
import { createContext, useContext } from "react";

export const SessionIdContext = createContext<string | null>(null);

export function useSessionId(): string | null {
  return useContext(SessionIdContext);
}
