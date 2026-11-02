/** 条目编号 N°001 — editorial 档案风, mono caps. */
interface Props {
  n: number | string;
  prefix?: string;
  pad?: number;
  className?: string;
}

export function EntryNumber({ n, prefix = "N°", pad = 3, className = "" }: Props) {
  const num = typeof n === "number" ? String(n).padStart(pad, "0") : n;
  return (
    <span
      className={`font-mono text-[10px] tracking-caps uppercase text-ink-400 ${className}`}
    >
      {prefix}
      {num}
    </span>
  );
}
