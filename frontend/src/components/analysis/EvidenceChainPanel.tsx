/**
 * 证据链面板 — 按假设纵切的证据视图 (故障可解释性证据链.md 方案 A).
 *
 * 点击候选假设榜 (HypothesisPanel.onSelect) → 本面板呈现该假设的:
 * 1. 分数瀑布: prior + support − contradiction − missing + bonus → 饱和分 (+llm_delta)
 * 2. 审计徽章: member_discrimination / M7 cap / B1 解 cap / E1 族加成 / E2 豁免
 * 3. 支持证据卡: 类型/方法/边强度/mapper 路由理由/关键观测 (频带·匹配峰·谐波族)
 * 4. 反证卡: 同构, 红系
 *
 * 数据 = GET /api/hypotheses/{sid}/evidence-map (与报告 hypothesis_evidence_matrix
 * 小节共用 reasoning/hypothesis_evidence_map 口径)。
 */
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { useLanguage } from "@/i18n";
import { formatHypothesisLabel } from "@/lib/hypothesisLabels";
import {
  getEvidenceMap,
  type EvidenceCard,
  type HypothesisEvidenceEntry,
} from "@/api/evidenceMap";

interface Props {
  sessionId: string | null;
  streaming: boolean;
  /** HypothesisPanel 选中的假设名 (AnalysisColumn 状态); null = 未选中 */
  selectedHypothesis: string | null;
}

const BADGE_LABEL: Record<string, string> = {
  member_discrimination: "成员判别",
  m7_low_impulsiveness_cap: "M7 低冲击 cap",
  b1_member_localizer_uncapped: "B1 成员峰解 cap",
  e1_family_localizer: "E1 族定位",
  e2_family_completeness_exempt: "E2 族豁免",
};

export function EvidenceChainPanel({ sessionId, streaming, selectedHypothesis }: Props) {
  const { language, t } = useLanguage();
  const query = useQuery({
    queryKey: ["evidence-map", sessionId, language],
    queryFn: () => getEvidenceMap(sessionId as string, language),
    enabled: sessionId != null,
    refetchInterval: streaming ? 4000 : false,
    staleTime: streaming ? 0 : 30_000,
  });

  const entry: HypothesisEvidenceEntry | null =
    (selectedHypothesis &&
      query.data?.hypotheses.find((h) => h.name === selectedHypothesis)) ||
    null;

  return (
    <div className="border border-rule bg-paper-soft shadow-card p-3.5 mt-4">
      <h2 className="font-display text-[13px] font-semibold border-b border-rule pb-1.5 mb-2.5 flex items-baseline gap-2">
        {t("证据链")}
        <span className="font-mono text-[9px] tracking-caps uppercase text-ink-400 font-semibold">
          evidence · per-hypothesis
        </span>
        {entry && (
          <span
            className="ml-auto font-mono text-[10px] text-ink-600 truncate max-w-[190px]"
            title={`${formatHypothesisLabel(entry.name, language)} (${entry.name})`}
          >
            {formatHypothesisLabel(entry.name, language, { compact: true })} · {entry.current_score.toFixed(3)} · {entry.confidence_level}
          </span>
        )}
      </h2>

      {sessionId == null ? (
        <div className="text-[11.5px] text-ink-400 py-3 text-center">{t("等待诊断启动")}</div>
      ) : !selectedHypothesis ? (
        <div className="text-[11.5px] text-ink-400 py-3 text-center">
          {language === "en" ? "Select a candidate above to inspect its complete evidence chain" : "点击上方候选假设 → 此处纵切呈现其完整证据链"}
        </div>
      ) : query.isLoading ? (
        <div className="text-[11.5px] text-ink-400 py-3 text-center">{t("加载中…")}</div>
      ) : !entry ? (
        <div className="text-[11.5px] text-ink-400 py-3 text-center">
          {language === "en"
            ? `No evidence data found for ${formatHypothesisLabel(selectedHypothesis, language)}`
            : `未找到假设「${formatHypothesisLabel(selectedHypothesis, language)}」的证据数据`}
        </div>
      ) : (
        /* key=假设名: 同一 evidence_id 常出现在多个假设的卡列表里, 若不强制重挂载,
           React 按 key 复用 DOM 节点, 原生 <details> 的展开状态会跨假设残留 —— 切换
           假设时整棵子树重建, 所有折叠状态回到默认 (组开/卡收)。 */
        <div key={entry.name} className="flex flex-col gap-2.5">
          <ScoreWaterfall entry={entry} />
          {entry.badges.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {entry.badges.map((b) => (
                <span
                  key={b.key}
                  className="font-mono text-[9.5px] tracking-caps uppercase px-1.5 py-0.5 border border-rule-strong bg-paper-deep text-ink-600"
                  title={String(b.value)}
                >
                  {language === "en" ? b.key : BADGE_LABEL[b.key] ?? b.key}: {String(b.value).slice(0, 24)}
                </span>
              ))}
            </div>
          )}
          <CardList title={language === "en" ? `Supporting evidence ${entry.supporting.length}` : `支持证据 ${entry.supporting.length}`} cards={entry.supporting} tone="support" />
          <CardList title={language === "en" ? `Contradictions ${entry.contradicting.length}` : `反证 ${entry.contradicting.length}`} cards={entry.contradicting} tone="refute" />
        </div>
      )}
    </div>
  );
}

function ScoreWaterfall({ entry }: { entry: HypothesisEvidenceEntry }) {
  const b = entry.breakdown;
  const items: { label: string; value: number | undefined; sign: 1 | -1 }[] = [
    { label: "prior", value: b.prior, sign: 1 },
    { label: "support", value: b.support_sum, sign: 1 },
    { label: "contradiction", value: b.contradiction_penalty, sign: -1 },
    { label: "missing", value: b.missing_penalty, sign: -1 },
    { label: "bonus", value: b.consistency_bonus, sign: 1 },
  ];
  return (
    <div className="font-mono text-[10.5px] leading-relaxed bg-paper-deep border-l-2 border-rule-strong px-2 py-1.5">
      <span className="text-ink-400 tracking-caps uppercase text-[9px] block mb-0.5">
        score waterfall
      </span>
      <span className="flex flex-wrap gap-x-2.5">
        {items.map(({ label, value, sign }) =>
          value == null ? null : (
            <span key={label} className={sign > 0 ? "text-emerald-700" : "text-rose-700"}>
              {sign > 0 ? "+" : "−"}
              {Math.abs(value).toFixed(3)} <span className="text-ink-400">{label}</span>
            </span>
          ),
        )}
        <span className="text-ink-700">
          → {b.deterministic_score?.toFixed(3) ?? entry.current_score.toFixed(3)} det
        </span>
        {b.llm_delta != null && b.llm_delta !== 0 && (
          <span className="text-ink-600">+{b.llm_delta.toFixed(3)} llm</span>
        )}
      </span>
    </div>
  );
}

function CardList({
  title,
  cards,
  tone,
}: {
  title: string;
  cards: EvidenceCard[];
  tone: "support" | "refute";
}) {
  const { language } = useLanguage();
  // 卡片受控展开集合 (React 接管 <details> open): 支撑"全部展开/收起"一键操作。
  // 外层 key={entry.name} 切换假设时重挂载 → 状态自动复位为默认 (全收起)。
  const [openIds, setOpenIds] = useState<Set<string>>(new Set());
  if (cards.length === 0 && tone === "refute") {
    return (
      <div className="text-[10.5px] text-ink-400">
        {language === "en" ? "No contradictory evidence — no deterministic evidence refutes this hypothesis" : "反证 0 条 — 无确定性证据反驳该假设"}
      </div>
    );
  }
  const allOpen = cards.length > 0 && cards.every((c) => openIds.has(c.evidence_id));
  const toggleCard = (id: string) =>
    setOpenIds((cur) => {
      const next = new Set(cur);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const toggleAll = () =>
    setOpenIds(allOpen ? new Set() : new Set(cards.map((c) => c.evidence_id)));
  // 两层折叠 (渐进披露): 组级 details 默认展开 (点标题整组收起),
  // 卡级受控 details 默认收起为一行头 (点卡下钻; 组标题右侧一键全展/全收)。
  return (
    <details open className="group/list">
      <summary className="cursor-pointer select-none list-none font-mono text-[9.5px] tracking-caps uppercase text-ink-400 mb-1 hover:text-ink-600 transition-colors flex items-baseline">
        <span className="inline-block transition-transform group-open/list:rotate-90 mr-1">▸</span>
        {title}
        {cards.length >= 2 && (
          <button
            onClick={(e) => {
              // 阻断 summary 默认切换与冒泡, 按钮只做批量展开/收起
              e.preventDefault();
              e.stopPropagation();
              toggleAll();
            }}
            className="ml-auto font-mono text-[9px] tracking-caps uppercase px-1.5 py-px border border-rule-strong text-ink-400 hover:text-ink hover:bg-paper-deep transition-colors"
            title={allOpen ? (language === "en" ? "Collapse all evidence cards" : "收起全部证据卡") : (language === "en" ? "Expand all evidence cards" : "展开全部证据卡")}
          >
            {allOpen ? (language === "en" ? "Collapse all" : "全部收起") : (language === "en" ? "Expand all" : "全部展开")}
          </button>
        )}
      </summary>
      <div className="flex flex-col gap-1">
        {cards.length === 0 ? (
          <div className="text-[10.5px] text-ink-400">{language === "en" ? "None — this hypothesis currently has prior support only" : "暂无 — 该假设当前仅由先验支撑"}</div>
        ) : (
          cards.map((c) => (
            <Card
              key={c.evidence_id}
              card={c}
              tone={tone}
              open={openIds.has(c.evidence_id)}
              onToggle={() => toggleCard(c.evidence_id)}
            />
          ))
        )}
      </div>
    </details>
  );
}

/* ------------------------------------------------------------------ */
/* 确定性领域词典 — 参照名/形态/带角色的物理含义是固定知识, 不需要 LLM。   */
/* ------------------------------------------------------------------ */

/** 参照基础名 → 中文短义。谐波后缀 (_family_Nx / -组合) 由 refLabel 解析。 */
const REF_ZH: [RegExp, string][] = [
  [/sun_relative_to_carrier/, "太阳轮相对行星架 f_srel"],
  [/sun_rotation_abs/, "太阳轮绝对转频 fs"],
  [/sun_local_fault/, "太阳轮故障特征 N·f_srel"],
  [/planet_local_fault/, "行星轮故障特征 GMF/Zp"],
  [/planet_spin/, "行星轮自转 f_pspin"],
  [/planet_pass/, "行星通过 N·fc"],
  [/ring_local_fault/, "齿圈故障特征 N·fc"],
  [/carrier_frequency/, "行星架转频 fc"],
  [/gmf/i, "啮合频率 GMF"],
];

const REF_EN: [RegExp, string][] = [
  [/sun_relative_to_carrier/, "sun relative to carrier f_srel"],
  [/sun_rotation_abs/, "absolute sun rotation fs"],
  [/sun_local_fault/, "sun fault characteristic N·f_srel"],
  [/planet_local_fault/, "planet fault characteristic GMF/Zp"],
  [/planet_spin/, "planet spin f_pspin"],
  [/planet_pass/, "planet pass N·fc"],
  [/ring_local_fault/, "ring fault characteristic N·fc"],
  [/carrier_frequency/, "carrier frequency fc"],
  [/gmf/i, "mesh frequency GMF"],
];

function refLabel(ref: string, language: "zh" | "en"): string {
  const harmonic = ref.match(/_family_(\d+)x/);
  const base = (language === "en" ? REF_EN : REF_ZH).find(([re]) => re.test(ref))?.[1] ?? "";
  if (!base) return "";
  return harmonic ? (language === "en" ? `${harmonic[1]}× harmonic of ${base}` : `${base} 的 ${harmonic[1]} 次谐波`) : base;
}

const KIND_META: Record<string, { tag: string; cls: string }> = {
  member_line_sun: { tag: "成员唯一线", cls: "text-emerald-700 border-emerald-700/50" },
  member_line_planet: { tag: "成员唯一线", cls: "text-emerald-700 border-emerald-700/50" },
  member_line_ring: { tag: "成员线", cls: "text-emerald-700 border-emerald-700/50" },
  ring_line_degenerate: { tag: "简并·需佐证", cls: "text-amber-700 border-amber-700/50" },
  geo_fingerprint: { tag: "几何偏差指纹", cls: "text-sky-700 border-sky-700/50" },
  combo_tone: { tag: "组合音", cls: "text-ink-400 border-rule-strong" },
  carrier_family: { tag: "载波系·不定位", cls: "text-ink-400 border-rule-strong" },
};
const KIND_EN: Record<string, string> = {
  member_line_sun: "member-specific", member_line_planet: "member-specific", member_line_ring: "member line",
  ring_line_degenerate: "degenerate; needs corroboration", geo_fingerprint: "geometry fingerprint",
  combo_tone: "combination tone", carrier_family: "carrier family; nonlocalizing",
};

const READING_ZH: Record<string, string> = {
  np_impulse: "N_p 次增强 → 离散冲击形态",
  geo_decay: "单调衰减 → 几何偏差/AM 失真形态",
  irregular: "形态不规则",
  single: "单谐波",
};
const READING_EN: Record<string, string> = {
  np_impulse: "N_p enhancement → discrete impact pattern", geo_decay: "monotonic decay → geometry deviation/AM distortion",
  irregular: "irregular pattern", single: "single harmonic",
};

const BAND_ROLE_ZH: Record<string, string> = {
  impulsive_candidate: "冲击候选带（kurtogram/SK 推荐）",
  gmf_modulation_band: "GMF 调制带",
  resonance: "共振解调带",
  degenerate_low_frequency: "退化低频带（定位证明力受限）",
  user_band: "人工/LLM 指定带（非锚定）",
  energy_peak_band: "能量峰带",
};
const BAND_ROLE_EN: Record<string, string> = {
  impulsive_candidate: "impact candidate band (kurtogram/SK)", gmf_modulation_band: "GMF modulation band",
  resonance: "resonance demodulation band", degenerate_low_frequency: "degenerate low-frequency band (limited localization)",
  user_band: "user/LLM-selected band (unanchored)", energy_peak_band: "energy peak band",
};

/** 规则模板生成"本卡解读"——从 kind/reading 计数合成, 确定性无幻觉。 */
function interpretCard(s: EvidenceCard["summary"], language: "zh" | "en"): string {
  const parts: string[] = [];
  const peaks = s.matched_peaks ?? [];
  const member = peaks.filter((p) => p.kind?.startsWith("member_line"));
  const carrier = peaks.filter((p) => p.kind === "carrier_family" || p.kind === "combo_tone");
  const degen = peaks.filter((p) => p.kind === "ring_line_degenerate");
  const geo = peaks.filter((p) => p.kind === "geo_fingerprint");
  if (member.length) {
    const names = [...new Set(member.map((p) => (p.kind === "member_line_sun" ? "sun" : p.kind === "member_line_planet" ? "planet" : "ring")))];
    parts.push(language === "en" ? `${member.length} member-specific lines (${names.join("/")}; localizing)` : `${member.length} 条成员唯一线（${names.join("/")}，可定位）`);
  }
  if (degen.length) parts.push(language === "en" ? `${degen.length} degenerate N·fc lines (cannot localize ring alone)` : `${degen.length} 条 N·fc 简并线（不能单独定位 ring）`);
  if (geo.length) parts.push(language === "en" ? `${geo.length} geometry deviation fingerprints (fs family)` : `${geo.length} 条几何偏差指纹（fs 族）`);
  if (carrier.length) parts.push(language === "en" ? `${carrier.length} carrier/combination tones (also in healthy gears; nonlocalizing)` : `${carrier.length} 条载波系/组合音（健康箱亦有，不定位成员）`);
  for (const f of s.families ?? []) {
    if (f.reading === "geo_decay")
      parts.push(language === "en" ? `${f.name} family decays monotonically → geometry deviation pattern` : `${f.name} 族单调衰减 → 几何偏差形态（成员支持被改道/打折）`);
    else if (f.reading === "np_impulse") parts.push(language === "en" ? `${f.name} family has N_p enhancement → discrete impact pattern` : `${f.name} 族 N_p 增强 → 离散冲击形态`);
  }
  if (s.band_role === "degenerate_low_frequency") parts.push(language === "en" ? "Degenerate low-frequency band: localization weight ×0.4" : "注意：退化低频带，本卡定位证明力 ×0.4");
  if (s.band_role === "user_band") parts.push(language === "en" ? "Unanchored band: member peaks do not independently localize" : "注意：非锚定选带，成员峰不构成独立定位");
  return parts.length ? parts.join(language === "en" ? "; " : "；") + (language === "en" ? "." : "。") : "";
}

/** 方法名与证据类型近重复时 (一方是另一方去掉 _check/_analysis/_spectrum 后缀的
 *  前缀) 不重复展示 —— 例: baseline_impulsiveness_check / baseline_impulsiveness。 */
function isTypeRedundant(method: string, evidenceType: string): boolean {
  const m = method.toLowerCase();
  const t = evidenceType.toLowerCase();
  if (!m || !t) return false;
  const strip = (x: string) => x.replace(/_(check|analysis|spectrum|detector|checker)$/g, "");
  return m.startsWith(t) || t.startsWith(strip(m)) || strip(m) === strip(t);
}

function Card({
  card,
  tone,
  open,
  onToggle,
}: {
  card: EvidenceCard;
  tone: "support" | "refute";
  open: boolean;
  onToggle: () => void;
}) {
  const { language } = useLanguage();
  const s = card.summary ?? {};
  // 收起态预览峰: 最强匹配峰 + 语义短签 —— 不带签会把简并线/载波线当"头条"误导扫读
  // (实例: 38.93Hz→齿圈故障特征 N·fc 实为简并线)。
  const p0 = s.matched_peaks?.[0];
  const p0Tag = p0?.kind ? (language === "en" ? KIND_EN[p0.kind] : KIND_META[p0.kind]?.tag) : undefined;
  const peek =
    (s.band ? `band ${s.band[0]}–${s.band[1]} Hz` : "") +
    (p0
      ? `${s.band ? " · " : ""}${p0.hz.toFixed(2)}Hz→${refLabel(p0.ref, language) || p0.ref}${p0Tag ? ` [${p0Tag}]` : ""}`
      : "");
  const reading = interpretCard(s, language);
  return (
    <details
      open={open}
      className={`group/card border-l-2 bg-paper-deep ${
        tone === "support" ? "border-emerald-700/60" : "border-rose-700/60"
      }`}
    >
      {/* 收起态一行头: 方法 + 类型 + 强度 + 首条观测截断 — 扫一眼即有全貌。
          受控模式: preventDefault 阻断原生切换, 由 CardList 的 openIds 驱动 open。 */}
      <summary
        onClick={(e) => {
          e.preventDefault();
          onToggle();
        }}
        className="cursor-pointer select-none list-none px-2 py-1.5 hover:bg-paper-soft/60 transition-colors"
      >
        {/* 头行不换行: 类型列可截断收缩 (悬停看全名), 强度恒在右侧同一行。
            方法名与类型名近重复 (如 baseline_impulsiveness_check /
            baseline_impulsiveness) 时隐藏类型, 避免长名挤换行。 */}
        <span className="flex items-baseline gap-2 flex-nowrap min-w-0">
          <span className="inline-block font-mono text-[9px] text-ink-400 transition-transform group-open/card:rotate-90 shrink-0">
            ▸
          </span>
          <span
            className="font-mono text-[10px] tracking-caps uppercase text-ink-600 font-semibold truncate min-w-0"
            title={card.method}
          >
            {card.method}
          </span>
          {!isTypeRedundant(card.method, card.evidence_type) && (
            <span
              className="font-mono text-[9.5px] text-ink-400 truncate min-w-0 shrink-[2]"
              title={card.evidence_type}
            >
              {card.evidence_type}
            </span>
          )}
          {card.edge_weight != null && (
            <span
              className={`font-mono text-[10px] ml-auto shrink-0 ${
                tone === "support" ? "text-emerald-700" : "text-rose-700"
              }`}
            >
              {tone === "support" ? "+" : "−"}
              {card.edge_weight.toFixed(3)}
            </span>
          )}
        </span>
        {peek && (
          <span className="block font-mono text-[9.5px] text-ink-400 leading-snug mt-0.5 truncate group-open/card:hidden pl-4">
            {peek}
          </span>
        )}
      </summary>
      {/* 展开态: 标签化行 (解调带/匹配峰/谐波族/指标) + 本卡解读 + 路由规则 */}
      <div className="px-2 pb-1.5 pl-6 flex flex-col gap-1">
        {s.band && (
          <Row label={language === "en" ? "Band" : "解调带"}>
            <span className="font-mono text-[10px] text-ink-600">
              {s.band[0]}–{s.band[1]} Hz
            </span>
            {s.band_role && (
              <span className="text-[9.5px] text-ink-400 ml-1.5">
                {(language === "en" ? BAND_ROLE_EN : BAND_ROLE_ZH)[s.band_role] ?? s.band_role}
              </span>
            )}
          </Row>
        )}
        {(s.matched_peaks?.length ?? 0) > 0 && (
          <Row label={language === "en" ? "Peaks" : "匹配峰"}>
            <span className="flex flex-col gap-0.5">
              {s.matched_peaks!.map((p, i) => {
                const meta = p.kind ? KIND_META[p.kind] : undefined;
                const zh = refLabel(p.ref, language);
                return (
                  <span key={i} className="flex items-baseline gap-1.5 flex-wrap">
                    <span className="font-mono text-[10px] text-ink-700">{p.hz.toFixed(2)} Hz</span>
                    <span className="text-[10px] text-ink-600">→ {zh || p.ref}</span>
                    {zh && <span className="font-mono text-[9px] text-ink-400">{p.ref}</span>}
                    {p.err != null && (
                      <span className="font-mono text-[9px] text-ink-400">err {(p.err * 100).toFixed(3)}%</span>
                    )}
                    {meta && (
                      <span className={`font-mono text-[8.5px] tracking-caps uppercase px-1 border ${meta.cls}`}>
                        {language === "en" ? KIND_EN[p.kind ?? ""] ?? meta.tag : meta.tag}
                      </span>
                    )}
                  </span>
                );
              })}
            </span>
          </Row>
        )}
        {(s.families?.length ?? 0) > 0 && (
          <Row label={language === "en" ? "Families" : "谐波族"}>
            <span className="flex flex-col gap-0.5">
              {s.families!.map((f, i) => (
                <span key={i} className="text-[10px] text-ink-600">
                  {refLabel(f.name ?? "", language) || f.name} · {f.completeness}/5 {language === "en" ? "orders" : "阶"}
                  {f.reading && (
                    <span className="text-ink-400 ml-1">{(language === "en" ? READING_EN : READING_ZH)[f.reading] ?? f.shape}</span>
                  )}
                </span>
              ))}
            </span>
          </Row>
        )}
        {s.metrics && (
          <Row label={language === "en" ? "Metrics" : "指标"}>
            <span className="font-mono text-[10px] text-ink-600 break-all">
              {Object.entries(s.metrics)
                .map(([k, v]) => `${k}=${typeof v === "number" ? v.toFixed(3) : String(v)}`)
                .join(" · ")}
            </span>
          </Row>
        )}
        {reading && (
          <Row label={language === "en" ? "Meaning" : "解读"}>
            <span className="text-[10px] text-ink-700 leading-snug">{reading}</span>
          </Row>
        )}
        {card.edge_rationale && (
          <Row label={language === "en" ? "Routing" : "路由"}>
            <span className="text-[9.5px] text-ink-400 leading-snug">{card.edge_rationale}</span>
          </Row>
        )}
        {card.quality_flags.length > 0 && (
          <div className="font-mono text-[9px] tracking-caps uppercase text-ink-400">
            {card.quality_flags.join(" · ")}
          </div>
        )}
      </div>
    </details>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[44px_1fr] gap-1.5 items-baseline">
      <span className="font-mono text-[8.5px] tracking-caps uppercase text-ink-400 text-right">
        {label}
      </span>
      <span>{children}</span>
    </div>
  );
}
