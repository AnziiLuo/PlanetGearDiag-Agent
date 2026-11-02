/** 共用折叠卡 — editorial flag-bar 风, 左侧全高色条 + 直角 + paper-soft 底. */
import { useState, type ReactNode } from "react";
import { ChevronRightIcon } from "@/components/marks/icons";

interface Props {
  title: ReactNode;
  summary?: ReactNode;
  children: ReactNode;
  defaultOpen?: boolean;
  /** 编号 / 标签 chip, 显示在 title 左侧 */
  badge?: ReactNode;
  /** 左侧 3px 全高色条 tailwind class, e.g. "bg-ink" / "bg-flag" / "bg-ink-300" */
  accentClass?: string;
}

export function CollapsibleCard({
  title,
  summary,
  children,
  defaultOpen = false,
  badge,
  accentClass = "bg-ink-300",
}: Props) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="my-2 border border-rule-strong bg-white overflow-hidden flex shadow-card">
      <span className={`w-[3px] shrink-0 ${accentClass}`} aria-hidden="true" />
      <div className="flex-1 min-w-0">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-paper-soft transition"
        >
          {badge && <span className="shrink-0">{badge}</span>}
          <span className="flex-1 text-sm text-ink truncate">{title}</span>
          {summary && (
            <span className="font-mono text-[11px] text-ink-400 truncate max-w-xs hidden sm:inline">
              {summary}
            </span>
          )}
          <span
            className={`text-ink-400 transition-transform shrink-0 ${open ? "rotate-90" : ""}`}
          >
            <ChevronRightIcon size={12} />
          </span>
        </button>
        {open && (
          <div className="border-t border-rule px-3 py-2 text-sm text-ink">
            {children}
          </div>
        )}
      </div>
    </div>
  );
}
