export type HypothesisLanguage = "zh" | "en";

interface HypothesisLabelEntry {
  zh: string;
  zhCompact: string;
  en: string;
  enCompact: string;
}

const HYPOTHESIS_LABELS: Record<string, HypothesisLabelEntry> = {
  sun_gear_local_fault: {
    zh: "太阳轮局部故障",
    zhCompact: "太阳轮局部故障",
    en: "Sun Gear Local Fault",
    enCompact: "Sun Gear Fault",
  },
  ring_gear_local_fault: {
    zh: "齿圈局部故障",
    zhCompact: "齿圈局部故障",
    en: "Ring Gear Local Fault",
    enCompact: "Ring Gear Fault",
  },
  planet_gear_local_fault: {
    zh: "行星轮局部故障",
    zhCompact: "行星轮局部故障",
    en: "Planet Gear Local Fault",
    enCompact: "Planet Gear Fault",
  },
  planet_bearing_fault: {
    zh: "行星轴承故障",
    zhCompact: "行星轴承故障",
    en: "Planet Bearing Fault",
    enCompact: "Planet Bearing",
  },
  carrier_modulation_only: {
    zh: "正常行星载波调制（无局部故障）",
    zhCompact: "正常载波调制",
    en: "Normal Carrier Modulation Only",
    enCompact: "Carrier Modulation",
  },
  input_shaft_or_sun_geometric_deviation: {
    zh: "输入轴/太阳轮几何偏差",
    zhCompact: "输入轴/太阳轮偏差",
    en: "Input-Shaft / Sun Geometric Deviation",
    enCompact: "Sun/Shaft Geometry",
  },
  planet_load_sharing_inequality: {
    zh: "行星间载荷分配不均",
    zhCompact: "行星均载不均",
    en: "Planet Load-Sharing Inequality",
    enCompact: "Planet Load Sharing",
  },
  load_fluctuation: {
    zh: "载荷波动或工况变化",
    zhCompact: "载荷/工况波动",
    en: "Load or Operating Fluctuation",
    enCompact: "Load Fluctuation",
  },
  sensor_mount_looseness: {
    zh: "传感器安装松动",
    zhCompact: "传感器松动",
    en: "Sensor Mounting Looseness",
    enCompact: "Sensor Looseness",
  },
  structural_resonance: {
    zh: "结构共振或壳体模态影响",
    zhCompact: "结构/壳体共振",
    en: "Structural or Housing Resonance",
    enCompact: "Structural Resonance",
  },
  lubrication_abnormality: {
    zh: "润滑相关异常",
    zhCompact: "润滑异常",
    en: "Lubrication Abnormality",
    enCompact: "Lubrication Issue",
  },
  tach_or_speed_reference_error: {
    zh: "转速参考或转速计不可靠",
    zhCompact: "转速参考误差",
    en: "Unreliable Speed / Tachometer Reference",
    enCompact: "Speed Ref. Error",
  },
  gear_config_input_error: {
    zh: "齿轮配置或几何参数输入错误",
    zhCompact: "齿轮参数错误",
    en: "Gear Geometry / Config Input Error",
    enCompact: "Gear Config Error",
  },
  non_planetary_or_external_source: {
    zh: "非行星或外部激励源",
    zhCompact: "外部激励源",
    en: "Non-Planetary / External Source",
    enCompact: "External Source",
  },
  distributed_gear_wear: {
    zh: "分布式齿轮磨损",
    zhCompact: "分布式磨损",
    en: "Distributed Gear Wear",
    enCompact: "Distributed Wear",
  },
  shaft_or_mechanical_modulation: {
    zh: "轴系/机械调制异常",
    zhCompact: "轴系机械调制",
    en: "Shaft / Mechanical Modulation",
    enCompact: "Shaft Modulation",
  },
};

function humanizeSnakeCase(raw: string): string {
  if (!raw.includes("_")) return raw;
  return raw
    .split("_")
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export function formatHypothesisLabel(
  name: string | null | undefined,
  language: HypothesisLanguage,
  options?: { compact?: boolean },
): string {
  if (!name) return "—";
  const key = name.trim();
  if (!key) return "—";
  const entry = HYPOTHESIS_LABELS[key];
  const compact = options?.compact ?? false;
  if (entry) {
    if (language === "en") return compact ? entry.enCompact : entry.en;
    return compact ? entry.zhCompact : entry.zh;
  }
  return humanizeSnakeCase(key);
}
