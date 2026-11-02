/**
 * 通用历史记录下拉: 收起时一行触发框, 展开后默认列 5 条 + "展开全部",
 * 每条右侧 × 可删 ("删除"= localStorage 隐藏, 不动后端 DB).
 */
import { useEffect, useRef, useState } from "react";
import { useLanguage } from "@/i18n";

export interface HistoryDropdownItem {
  id: string;
  label: string;
  /** 可选 hover 提示 (如完整 signal_id, 作副标识); 收起框与展开项均生效. */
  title?: string;
}

interface Props {
  items: HistoryDropdownItem[];
  /** 当前选中 id; null = 未选 (触发框显示 placeholder) */
  value: string | null;
  onSelect: (id: string | null) => void;
  placeholder: string;
  /** localStorage key, 记录被隐藏的 id */
  storageKey: string;
  disabled?: boolean;
}

const COLLAPSED_COUNT = 5;

const TRIGGER_CLS =
  "w-full border border-rule bg-paper-soft px-2 py-1 text-[13px] text-left flex items-center justify-between gap-2 focus:border-ink focus:outline-none disabled:opacity-40 disabled:cursor-not-allowed";

function loadHidden(storageKey: string): string[] {
  try {
    const parsed = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
    return Array.isArray(parsed) ? parsed.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}

export function HistoryDropdown({
  items,
  value,
  onSelect,
  placeholder,
  storageKey,
  disabled = false,
}: Props) {
  const { language, t } = useLanguage();
  const [hidden, setHidden] = useState<string[]>(() => loadHidden(storageKey));
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
        setExpanded(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [open]);

  const hideItem = (id: string) => {
    const next = [...hidden, id];
    setHidden(next);
    if (id === value) onSelect(null);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      /* localStorage 不可用时仅本次会话生效 */
    }
  };

  const visible = items.filter((it) => !hidden.includes(it.id));
  const shown = expanded ? visible : visible.slice(0, COLLAPSED_COUNT);
  const overflow = visible.length - COLLAPSED_COUNT;
  const selected = value ? items.find((it) => it.id === value) : undefined;

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        disabled={disabled}
        title={selected?.title}
        onClick={() => {
          setOpen((v) => !v);
          setExpanded(false);
        }}
        className={`${TRIGGER_CLS} ${selected ? "text-ink" : "text-ink-400 hover:text-ink"} font-mono text-[12px]`}
      >
        <span className="truncate">{selected ? selected.label : placeholder}</span>
        <span className="shrink-0 text-[10px]">{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div className="absolute left-0 right-0 top-full z-20 mt-px border border-rule-strong bg-paper-soft shadow-card max-h-72 overflow-y-auto">
          {visible.length === 0 && (
            <div className="px-2 py-1.5 font-mono text-[11px] text-ink-400">
              ({t("无历史记录")})
            </div>
          )}
          {shown.map((it) => (
            <div key={it.id} className="flex items-start group">
              <button
                type="button"
                title={it.title}
                onClick={() => {
                  onSelect(it.id);
                  setOpen(false);
                  setExpanded(false);
                }}
                className="flex-1 min-w-0 text-left px-2 py-1.5 font-mono text-[11.5px] text-ink-700 hover:bg-paper-deep hover:text-ink transition whitespace-normal break-words leading-relaxed"
              >
                {it.label}
              </button>
              <button
                type="button"
                onClick={() => hideItem(it.id)}
                title={t("从历史中删除 (仅隐藏, 不影响后端数据)")}
                aria-label={t("删除该历史记录")}
                className="shrink-0 px-2 py-1.5 text-ink-300 hover:text-flag opacity-0 group-hover:opacity-100 transition"
              >
                ×
              </button>
            </div>
          ))}
          {!expanded && overflow > 0 && (
            <button
              type="button"
              onClick={() => setExpanded(true)}
              className="w-full px-2 py-1.5 font-mono text-[10px] tracking-caps uppercase text-ink-400 hover:text-ink hover:bg-paper-deep transition text-left"
            >
              + {language === "en" ? "Show all" : "展开全部"} ({visible.length})
            </button>
          )}
        </div>
      )}
    </div>
  );
}
