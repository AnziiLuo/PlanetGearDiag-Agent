/**
 * Sidebar config 内部聚合类型 - 三个 section 各自输出一个 patch, 由 Sidebar 合成 StartPayload.
 *
 * 设计原则:
 * - reuse 模式: 选历史 id, 不需要再补充字段
 * - create 模式: 填表, sidebar 在 start 时 POST 创建并拿到 id
 * - 转速 (rpm + 速度构件) 属于"采集工况", 放在 SignalSelection 里;
 *   后端理论计算优先读 signal.nominal_speed, asset.gear_config.nominal_speed
 *   仅用于兼容历史数据.
 */
import type { GearConfig, Member, SensorConfig } from "@/api/types";

export type GearMode = "reuse" | "create";

/** GearCreate 用的齿轮配置 (不含 nominal_speed). */
export type GearTeethConfig = Omit<Partial<GearConfig>, "nominal_speed">;

export interface GearReuse {
  mode: "reuse";
  assetId: string | null;
}

export interface GearCreate {
  mode: "create";
  draft: {
    asset_name: string;
    gearbox_type: string;
    gear_config: GearTeethConfig;
    sensors: SensorConfig[];
  };
}

export type GearSelection = GearReuse | GearCreate;

export type SignalMode = "reuse" | "upload";

/** 采集工况, 跟 signal 走. nominal_speed_member 默认 'sun'. */
export interface OperatingCondition {
  nominal_speed_rpm: number;
  nominal_speed_member: Member;
}

export interface SignalReuse {
  mode: "reuse";
  signalId: string | null;
}

export interface SignalUpload {
  mode: "upload";
  draft: {
    sampling_rate_hz: number;
    signal_unit: string;
    channel_names: string[];
    tachometer_available: boolean;
    description?: string;
    file: File | null;
  };
  operating: OperatingCondition;
}

export type SignalSelection = SignalReuse | SignalUpload;
