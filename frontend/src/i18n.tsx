import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export type Language = "zh" | "en";

const english: Record<string, string> = {
  "诊断语言": "Diagnostic language",
  "页面、分析记录和报告使用所选语言；开始后锁定。历史记录保持原文。": "The interface, new analysis and report use this language. It locks when diagnosis starts; existing records retain their original text.",
  "齿轮结构": "Gear topology", "诊断信号": "Diagnostic signal", "诊断目标": "Diagnostic objective",
  "复用": "Reuse", "新建": "Create", "上传": "Upload",
  "开始诊断": "Start diagnosis", "开始新诊断": "New diagnosis", "诊断进行中": "Diagnosis in progress",
  "启动中": "Starting", "停止中": "Stopping", "停止": "Stop",
  "报告渲染中": "Rendering report", "打开报告": "Open report", "未知错误": "Unknown error",
  "本次诊断已结束. 点下方按钮重新输入配置启动下一次.": "Diagnosis complete. Use the button below to configure a new run.",
  "等待诊断启动": "Waiting for diagnosis to start", "加载中…": "Loading…",
  "候选假设": "Candidate hypotheses", "频谱观测": "Spectrum observation", "证据链": "Evidence chain",
  "探索 ≤40%": "Explore ≤40%", "定位 40–80%": "Localize 40–80%", "收尾": "Finalize",
  "controller 启动中…": "Controller starting…", "controller 启动中, 通常 5–15 秒": "Controller starting; usually 5–15 seconds",
  "判别证据": "Discriminating evidence", "自动审计检出可能的幻觉": "Automated audit found possible hallucinations",
  "完整 deterministic 审计数据": "Full deterministic audit data", "LLM 分析全文": "Full LLM analysis",
  "无历史记录": "No history", "删除该历史记录": "Remove this history entry",
  "从历史中删除 (仅隐藏, 不影响后端数据)": "Remove from history (hidden locally; source data is retained)",
  "选择资产": "Select asset", "选择信号": "Select signal", "先选齿轮资产": "Select gear asset first",
  "历史目标 (选中即填入下方)": "Previous objectives (select to fill below)",
};

export function translate(language: Language, source: string): string {
  return language === "en" ? english[source] ?? source : source;
}

interface LanguageState {
  language: Language;
  setLanguage: (language: Language) => void;
  restoreLanguage: (language: Language) => void;
  locked: boolean;
  setLocked: (locked: boolean) => void;
  t: (source: string) => string;
}

const LanguageContext = createContext<LanguageState | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguageState] = useState<Language>(() => {
    try { return (localStorage.getItem("planetgear.language") ?? localStorage.getItem("planetgear.report-language")) === "en" ? "en" : "zh"; }
    catch { return "zh"; }
  });
  const [locked, setLocked] = useState(false);
  const setLanguage = (next: Language) => {
    if (locked) return;
    setLanguageState(next);
    try { localStorage.setItem("planetgear.language", next); } catch { /* optional */ }
  };
  const restoreLanguage = (next: Language) => {
    setLanguageState(next);
    try { localStorage.setItem("planetgear.language", next); } catch { /* optional */ }
  };
  useEffect(() => { document.documentElement.lang = language === "en" ? "en" : "zh-CN"; }, [language]);
  return <LanguageContext.Provider value={{ language, setLanguage, restoreLanguage, locked, setLocked, t: (source) => translate(language, source) }}>{children}</LanguageContext.Provider>;
}

export function useLanguage(): LanguageState {
  const value = useContext(LanguageContext);
  if (!value) throw new Error("LanguageProvider is missing");
  return value;
}
