/**
 * 档案条目头 — §N + Fraunces 标题 + 右对齐 mono caps 元数据 + 底分隔线.
 * 用于 Sidebar 三个 ConfigSection (GearConfig / SignalSource / Goal).
 */
import type { ReactNode } from "react";

interface Props {
  index: string;
  title: string;
  meta?: ReactNode;
  rule?: "thin" | "double" | "none";
}

export function SectionHeading({ index, title, meta, rule = "thin" }: Props) {
  const ruleCls =
    rule === "double" ? "rule-double" : rule === "none" ? "" : "rule-h";
  return (
    <header className="space-y-1.5">
      <div className="flex items-baseline gap-3">
        <span className="font-mono text-[10px] tracking-caps uppercase text-ink-400">
          {index}
        </span>
        <h3 className="font-display text-[15px] font-medium text-ink leading-none">
          {title}
        </h3>
        {meta && (
          <span className="ml-auto font-mono text-[10px] tracking-caps uppercase text-ink-400">
            {meta}
          </span>
        )}
      </div>
      {ruleCls && <div className={`${ruleCls} mb-2`} />}
    </header>
  );
}
