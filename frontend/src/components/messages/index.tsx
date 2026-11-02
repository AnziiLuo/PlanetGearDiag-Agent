/**
 * Message renderer 工厂 - 按 message_type dispatch.
 *
 * message_type 分类:
 * 1. controller `_record_step` 系列 `react_*`     → ToolCallMessage (默认)
 * 2. controller `_tool_*` 语义消息                 → 专用 renderer
 *    - finding             → FindingMessage
 *    - hypothesis_update   → HypothesisUpdateMessage
 *    - finalize            → FinalizeMessage
 *    - report_draft        → ReportDraftMessage
 * 3. 错误类                                        → ErrorMessage
 *    - react_parse_error / react_llm_error
 */
import type { AgentMessage } from "@/api/types";
import { ToolCallMessage } from "./ToolCallMessage";
import { FindingMessage } from "./FindingMessage";
import { HypothesisUpdateMessage } from "./HypothesisUpdateMessage";
import { FinalizeMessage } from "./FinalizeMessage";
import { ReportDraftMessage } from "./ReportDraftMessage";
import { ErrorMessage } from "./ErrorMessage";

export function renderMessage(message: AgentMessage) {
  switch (message.message_type) {
    case "finding":
      return <FindingMessage message={message} />;
    case "hypothesis_update":
      return <HypothesisUpdateMessage message={message} />;
    case "finalize":
      return <FinalizeMessage message={message} />;
    case "report_draft":
      return <ReportDraftMessage message={message} />;
    case "react_parse_error":
    case "react_llm_error":
      return <ErrorMessage message={message} />;
    default:
      // 默认走 ToolCallMessage, 覆盖所有 react_* 标准动作
      return <ToolCallMessage message={message} />;
  }
}
