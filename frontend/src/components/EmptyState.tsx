/** 启动前的占位界面 — editorial 档案扉页风, 居中行星齿轮 + Fraunces 大标题. */
import { PlanetGearMark } from "@/components/marks/PlanetGearMark";
import { useLanguage } from "@/i18n";

export function EmptyState() {
  const { language, t } = useLanguage();
  return (
    <div className="h-full overflow-y-auto bg-paper px-8 relative">
      <div className="min-h-full flex items-center justify-center py-8">
      <div className="max-w-xl text-center">
        <div className="flex justify-center mb-8">
          <PlanetGearMark size={220} spin spinDuration={12} opacity={0.9} />
        </div>

        <div className="font-mono text-[10px] tracking-caps uppercase text-ink-400 mb-2">
          VIBRATION DIAGNOSTIC ATLAS · VOL.I
        </div>
        <h2 className="font-display text-3xl text-ink leading-tight mb-1">
          Planetary Gearbox
        </h2>
        <h2 className="font-display text-3xl italic text-ink-700 leading-tight mb-6">
          Fault Diagnosis
        </h2>

        <div className="rule-double border-0 border-t mx-auto w-32 mb-6" />

        <p className="text-[13px] leading-relaxed text-ink-700 mb-8">
          {language === "en" ? "Fill in" : "左侧依次填写"}
          <span className="font-display italic text-ink"> {t("齿轮结构")} </span>
          ·
          <span className="font-display italic text-ink"> {t("诊断信号")} </span>
          ·
          <span className="font-display italic text-ink"> {t("诊断目标")} </span>
          {language === "en" ? ", then select" : "后, 点"}
          <span className="inline-block border border-ink-300 px-2 py-0.5 mx-1 font-mono text-[10px] tracking-caps uppercase text-ink">
            ▶ {t("开始诊断")}
          </span>
          {language === "en" ? ". The agent will call skills and stream its reasoning here." : "—— agent 会自主调用 skill, 实时把推理过程推到这里."}
        </p>

        <div className="rule-h border-0 border-t mx-auto w-48 mb-3" />
        <div className="font-mono text-[10px] tracking-caps uppercase text-ink-400">
          TYPICAL CYCLE · 3–15 MIN · {language === "en" ? "5–60 s per step" : "单步 5–60s"}
        </div>

        {/* 方法学预览: 确定性地板 + LLM 增量 (前端修改建议.md §四, 启动前亮出架构卖点) */}
        <div className="mt-7 mx-auto max-w-lg text-left border border-rule bg-paper-soft shadow-card px-4 py-3">
          <div className="font-mono text-[10px] tracking-caps uppercase text-ink-400 mb-2">
            METHOD · {language === "en" ? "Deterministic foundation + LLM increment" : "确定性地板 + LLM 增量"}
          </div>
          <div className="flex flex-wrap items-center gap-y-1 font-mono text-[10.5px] text-ink-600">
            {[
              "spectral_recon",
              "speed_refiner",
              "kurtogram",
              "envelope×N",
              "matcher",
              "rule_checker",
            ].map((node) => (
              <span key={node} className="flex items-center">
                <span className="border border-flag/40 bg-flag/[.07] text-flag px-1.5 py-px rounded-sm whitespace-nowrap">
                  {node}
                </span>
                <span className="px-1 text-ink-300">→</span>
              </span>
            ))}
            <span className="border border-agent/40 bg-agent/[.07] text-agent px-1.5 py-px rounded-sm whitespace-nowrap">
              {language === "en" ? "LLM incremental discrimination" : "LLM 增量判别"}
            </span>
            <span className="px-1 text-ink-300">→</span>
            <span className="border border-agent/40 bg-agent/[.07] text-agent px-1.5 py-px rounded-sm whitespace-nowrap">
              {language === "en" ? "Report" : "报告"}
            </span>
          </div>
          <div className="mt-2 text-[11px] leading-relaxed text-ink-400">
            {language === "en" ? "The first six steps form a deterministic core: reproducible and auditable without an LLM. The LLM adds discrimination and interpretation; every conclusion traces back to evidence." : "前 6 步为确定性核心链——不依赖 LLM、可复现、可审计；LLM 只做增量判别与解释，每个结论均可溯源到证据。"}
          </div>
        </div>
      </div>
      </div>
    </div>
  );
}
