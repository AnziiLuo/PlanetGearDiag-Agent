/** 共用 markdown 渲染 — react-markdown + remark-gfm, 样式由 globals.css 的 .prose 接管. */
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

interface Props {
  children: string;
  /** 紧凑模式: 段落 / 列表项 margin 收紧 */
  compact?: boolean;
}

export function Markdown({ children, compact }: Props) {
  return (
    <div
      className={`prose max-w-none text-[13px] leading-relaxed ${compact ? "[&_p]:my-1 [&_li]:my-0" : ""}`}
    >
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{children}</ReactMarkdown>
    </div>
  );
}
