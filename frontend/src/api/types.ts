/**
 * 与后端 Pydantic schema 对齐的 TS 类型。
 *
 * 维护原则: 此文件是手工同步 schemas/*.py 的镜像; 后端字段变了要回来改。
 * 关键 schema 对照:
 * - schemas/asset_schema.py:AssetResponse
 * - schemas/signal_schema.py:SignalRecord / SignalUploadMeta
 * - schemas/session_schema.py:DiagnosticSessionResponse
 * - schemas/agent_schema.py:AgentRunRecord / AgentMessageRecord
 * - schemas/agentic_schema.py:AgenticRunCreateRequest / AgenticRunSummary
 * - schemas/gear_schema.py:GearConfigModel / NominalSpeed
 */

// ----- gear / asset -----

export type Member = "sun" | "ring" | "carrier";

export interface NominalSpeed {
  member: Member;
  value: number;
  unit: "rpm" | "hz";
}

export interface GearConfig {
  sun_teeth: number | null;
  planet_teeth: number | null;
  ring_teeth: number | null;
  planet_count: number | null;
  fixed_member: Member | null;
  input_member: Member | null;
  output_member: Member | null;
  nominal_speed: NominalSpeed | null;
}

export interface SensorConfig {
  channel_name: string;
  sensor_type: string;
  position: string | null;
  unit: string | null;
}

export interface AssetResponse {
  asset_id: string;
  asset_name: string;
  gearbox_type: string;
  gear_config: GearConfig;
  sensors: SensorConfig[];
  created_at: string | null;
}

export interface AssetCreatePayload {
  asset_name: string;
  gearbox_type: string;
  gear_config: Partial<GearConfig>;
  sensors: SensorConfig[];
}

// ----- signal -----

export interface SignalRecord {
  signal_id: string;
  asset_id: string;
  file_uri: string;
  sampling_rate_hz: number;
  signal_unit: string;
  channel_count: number;
  duration_sec: number;
  file_format: string;
  channel_names: string[];
  tachometer_available: boolean;
  description: string | null;
  // 原始上传文件名, 来自 metadata_json["filename"]; 老信号为 null → 前端回退 signal_id.
  filename: string | null;
  // Phase 1 nominal_speed 迁移: 转速跟信号走, 由 metadata_json["nominal_speed"]
  // 反序列化得到. 历史信号若无此字段则为 null (兜底回 asset.gear_config.nominal_speed).
  nominal_speed: NominalSpeed | null;
}

export interface SignalUploadResponse {
  signal: SignalRecord;
  warnings: string[];
}

// ----- session -----

export type SessionStatus =
  | "created"
  | "ingesting"
  | "ready"
  | "running"
  | "completed"
  | "failed";

export interface DiagnosticSessionResponse {
  session_id: string;
  asset_id: string;
  signal_ids: string[];
  user_goal: string;
  status: SessionStatus;
  blackboard_initialized: boolean;
  created_at: string;
}

export interface SessionCreatePayload {
  asset_id: string;
  signal_ids: string[];
  user_goal: string;
}

// ----- agentic run -----

export interface AgentRunRecord {
  agent_run_id: string;
  session_id: string;
  status: string; // created / running / completed / stopped / failed
  run_mode: string;
  provider: string;
  allow_human_gate: boolean;
  max_steps: number;
  current_step_index: number;
  goal: string;
  report_language: "zh" | "en";
  last_error: string | null;
  disabled_modules: string[];
  created_at: string | null;
  updated_at: string | null;
}

export interface AgenticRunCreatePayload {
  session_id: string;
  report_language?: "zh" | "en";
  provider?: string;
  max_steps?: number;
  goal_override?: string;
}

export interface AgenticRunSummary {
  session_id: string;
  agent_run_id: string;
  status: string;
  steps_used: number;
  max_steps: number;
  skills_called: string[];
  rag_questions: string[];
  hypothesis_updates: Record<string, unknown>[];
  notes: string[];
  finalized: Record<string, unknown> | null;
}

// ----- agent messages (SSE 推 + history 拉) -----

/** 后端 SSE 推送 + GET /messages 返回的 raw message 形状. */
export interface RawAgentMessage {
  agent_message_id: string;
  agent_run_id: string;
  step_index: number;
  role: string;
  /** react_call_skill / react_query_rag / react_note_finding / react_update_hypothesis /
   *  react_finalize / react_list_skills / react_read_blackboard / react_run_critic /
   *  react_assess_confidence / react_generate_report / react_parse_error / react_llm_error /
   *  finalize 等 */
  message_type: string;
  /** content 是序列化的 JSON 字符串, 形如:
   *  '{"thought":"...","action":{"name":"call_skill","args":{...}},
   *   "observation_status":"ok","latency_ms":1234}'
   *  (controller `_record_step` 写入, see agents/agentic_controller.py:1648) */
  content: string;
  created_at: string | null;
}

/** content 字符串 JSON.parse 之后的形状. controller 视为标准内部协议. */
export interface ParsedMessageContent {
  /** Language used to produce this diagnostic message; absent on legacy runs. */
  output_language?: "zh" | "en";
  thought?: string;
  action?: {
    name: string;
    args?: Record<string, unknown>;
  };
  observation_status?: "ok" | "error" | string | null;
  observation?: unknown;
  /** P2-1 (前端修改建议 §五): controller `_observation_for_message` 写入的紧凑
   *  observation, 供消息卡摘要行 / 证据 chip 消费。老消息无此键。 */
  observation_compact?: ObservationCompact | null;
  latency_ms?: number;
  [extra: string]: unknown;
}

/** observation_compact 的 call_skill 形状 (其余动作为任意紧凑 dict). */
export interface ObservationCompact {
  status?: string | null;
  tool_call_id?: string;
  evidence_ids?: string[];
  evidences?: CompactEvidence[];
  rag_anchor?: string;
  answer_preview?: string;
  [extra: string]: unknown;
}

export interface CompactEvidence {
  evidence_id: string;
  evidence_type: string;
  method: string;
  confidence_hint: number | null;
  supports: string[];
  observed: Record<string, unknown>;
}

/** 解析后的 message - 前端组件直接消费的形态. */
export interface AgentMessage {
  agent_message_id: string;
  step_index: number;
  message_type: string;
  created_at: string | null;
  parsed: ParsedMessageContent;
}

// ----- artifact -----

export interface ArtifactRecord {
  artifact_id: string;
  session_id: string | null;
  uri: string;
  mime_type: string | null;
  description: string | null;
  // ... 其他字段不在前端消费,略
  [extra: string]: unknown;
}
