/** §3 诊断目标 — 从历史 user_goal 选 / 重新输入.
 *
 * 历史条目来自 sessions 表派生的 distinct user_goal, 真删除会连带诊断
 * session 与审计数据, 因此"删除"只是前端隐藏 (localStorage), DB 不动.
 */
import { useGoalHistory } from "@/hooks/useGoalHistory";
import { SectionHeading } from "@/components/typo/SectionHeading";
import { HistoryDropdown } from "./HistoryDropdown";
import { useLanguage } from "@/i18n";

interface Props {
  value: string;
  onChange: (v: string) => void;
}

export function GoalSection({ value, onChange }: Props) {
  const { language, t } = useLanguage();
  const { data: history = [] } = useGoalHistory();

  return (
    <section className="space-y-2">
      <SectionHeading index="§3" title={t("诊断目标")} meta="OBJECTIVE" />
      {history.length > 0 && (
        <HistoryDropdown
          items={history.map((g) => ({ id: g, label: g }))}
          value={null}
          onSelect={(g) => g && onChange(g)}
          placeholder={`— ${t("历史目标 (选中即填入下方)")} —`}
          storageKey="pgd.hiddenGoals"
        />
      )}
      <textarea
        rows={4}
        className="w-full border border-rule bg-paper-soft px-2 py-1.5 font-mono text-[12.5px] text-ink placeholder:text-ink-300 focus:border-ink focus:outline-none leading-relaxed"
        placeholder={
          language === "en" ? "Example: sun34/planet36/ring106/4P planetary gearbox; sun input, 1800 rpm, fs=20 kHz. Determine whether there is a gear fault, its severity and location." : '例: 已知 sun34/planet36/ring106/4P 行星齿轮箱, 输入 sun, 转速 1800rpm, fs=20kHz; 判断当前是否存在齿轮故障 + 严重度 + 定位.'
        }
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </section>
  );
}
