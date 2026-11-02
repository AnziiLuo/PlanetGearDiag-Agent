/**
 * 启动诊断的串联 orchestration:
 * 1. asset:  历史 → 用现 id;  新建 → POST /api/assets (不带 nominal_speed, 转速跟信号走)
 * 2. signal: 历史 → 用现 id;  上传 → POST /api/signals/upload 含 nominal_speed
 * 3. session: POST /api/diagnosis/start
 * 4. agentic run: POST /api/agentic-runs + POST /{id}/start
 *
 * Phase 1 nominal_speed 迁移 (前端设计修改计划 §A):
 * 转速概念上属于采集工况, 改成跟信号走. signal 上传时附带 nominal_speed,
 * 后端理论计算优先读取 signal.nominal_speed, asset.gear_config.nominal_speed
 * 仅作为历史数据 fallback. 这边不再调 patchAssetGearConfig.
 *
 * 抛 Error 时上层 (Sidebar) 显示 toast。任意一步失败都让用户看到原因。
 */
import { createAsset } from "@/api/assets";
import { uploadSignal } from "@/api/signals";
import { startSession } from "@/api/sessions";
import { createAgenticRun, startAgenticRun } from "@/api/agentic";
import type {
  GearSelection,
  OperatingCondition,
  SignalSelection,
} from "@/components/sidebar-types";
import type { GearConfig, NominalSpeed } from "@/api/types";

export interface StartConfig {
  gear: GearSelection;
  signal: SignalSelection;
  goal: string;
  reportLanguage?: "zh" | "en";
}

export interface StartResult {
  asset_id: string;
  signal_id: string;
  session_id: string;
  agent_run_id: string;
}

function operatingToNominal(op: OperatingCondition): NominalSpeed {
  return {
    member: op.nominal_speed_member,
    value: op.nominal_speed_rpm,
    unit: "rpm",
  };
}

export async function runStartSequence(
  config: StartConfig,
): Promise<StartResult> {
  const en = config.reportLanguage === "en";
  // 0) 前置校验
  if (!config.goal.trim()) {
    throw new Error(en ? "Enter a diagnostic objective (user_goal)" : "请填写诊断目标 (user_goal)");
  }

  // 1) asset — 不带 nominal_speed; 转速走 signal upload.
  let assetId: string;
  if (config.gear.mode === "reuse") {
    if (!config.gear.assetId)
      throw new Error(en ? "Select a gear asset (or create a new one)" : "请选择齿轮资产 (或切到自定义齿数模式)");
    assetId = config.gear.assetId;
  } else {
    // 新建 asset 时要求一起上传信号 (转速跟信号走的约束)
    const draft = config.gear.draft;
    if (config.signal.mode !== "upload") {
      throw new Error(
        en ? "Creating a gear asset requires uploading a new signal because speed belongs to the signal. To reuse a signal, select an existing asset." : "新建齿轮资产时必须同时上传新信号 (转速跟着信号走). 若想复用历史信号, 请改选历史资产.",
      );
    }
    const gearConfig: Partial<GearConfig> = { ...draft.gear_config };
    const asset = await createAsset({
      asset_name: draft.asset_name,
      gearbox_type: draft.gearbox_type,
      gear_config: gearConfig,
      sensors: draft.sensors,
    });
    assetId = asset.asset_id;
  }

  // 2) signal — upload 模式直接把转速塞 multipart 给 /api/signals/upload
  let signalId: string;
  if (config.signal.mode === "reuse") {
    if (!config.signal.signalId)
      throw new Error(en ? "Select a previous signal (or upload a new file)" : "请选择历史信号 (或切到上传新文件模式)");
    signalId = config.signal.signalId;
  } else {
    const draft = config.signal.draft;
    if (!draft.file) throw new Error(en ? "Upload a signal file" : "请上传信号文件");
    const upload = await uploadSignal({
      asset_id: assetId,
      sampling_rate_hz: draft.sampling_rate_hz,
      signal_unit: draft.signal_unit,
      channel_names: draft.channel_names,
      tachometer_available: draft.tachometer_available,
      description: draft.description,
      nominal_speed: operatingToNominal(config.signal.operating),
      file: draft.file,
    });
    signalId = upload.signal.signal_id;
  }

  // 3) session
  const session = await startSession({
    asset_id: assetId,
    signal_ids: [signalId],
    user_goal: config.goal,
  });

  // 4) agentic run
  const run = await createAgenticRun({
    session_id: session.session_id,
    report_language: config.reportLanguage ?? "zh",
  });
  await startAgenticRun(run.agent_run_id);

  return {
    asset_id: assetId,
    signal_id: signalId,
    session_id: session.session_id,
    agent_run_id: run.agent_run_id,
  };
}
