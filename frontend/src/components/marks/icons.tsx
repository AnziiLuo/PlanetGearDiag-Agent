/**
 * Line-art icons — editorial 风, 替代 emoji.
 *
 * 所有 icon 共用 24×24 viewBox + currentColor stroke + 1.4 stroke-width,
 * 调用方通过 className 控制颜色 / 尺寸.
 */
import type { SVGProps } from "react";

interface IconProps extends Omit<SVGProps<SVGSVGElement>, "ref"> {
  size?: number;
}

function Base({
  size = 14,
  children,
  ...rest
}: IconProps & { children: React.ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...rest}
    >
      {children}
    </svg>
  );
}

export function WrenchIcon(p: IconProps) {
  return (
    <Base {...p}>
      <path d="M14.7 6.3a3.5 3.5 0 0 0-4.6 4.6l-6.6 6.6 2.4 2.4 6.6-6.6a3.5 3.5 0 0 0 4.6-4.6l-2.1 2.1-1.8-1.8z" />
    </Base>
  );
}

export function BookIcon(p: IconProps) {
  return (
    <Base {...p}>
      <path d="M4 4.5h6a2 2 0 0 1 2 2v13a1.5 1.5 0 0 0-1.5-1.5H4z" />
      <path d="M20 4.5h-6a2 2 0 0 0-2 2v13a1.5 1.5 0 0 1 1.5-1.5H20z" />
    </Base>
  );
}

export function ListIcon(p: IconProps) {
  return (
    <Base {...p}>
      <line x1="9" y1="6" x2="20" y2="6" />
      <line x1="9" y1="12" x2="20" y2="12" />
      <line x1="9" y1="18" x2="20" y2="18" />
      <circle cx="5" cy="6" r="0.9" fill="currentColor" stroke="none" />
      <circle cx="5" cy="12" r="0.9" fill="currentColor" stroke="none" />
      <circle cx="5" cy="18" r="0.9" fill="currentColor" stroke="none" />
    </Base>
  );
}

export function EyeIcon(p: IconProps) {
  return (
    <Base {...p}>
      <path d="M2.5 12s3.5-6.5 9.5-6.5S21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" />
      <circle cx="12" cy="12" r="2.6" />
    </Base>
  );
}

export function ShieldIcon(p: IconProps) {
  return (
    <Base {...p}>
      <path d="M12 3.2 4.5 6v6.4c0 4 3.2 7.4 7.5 8.4 4.3-1 7.5-4.4 7.5-8.4V6z" />
    </Base>
  );
}

export function BarChartIcon(p: IconProps) {
  return (
    <Base {...p}>
      <line x1="5.5" y1="20" x2="5.5" y2="14" />
      <line x1="12" y1="20" x2="12" y2="9" />
      <line x1="18.5" y1="20" x2="18.5" y2="5" />
      <line x1="3" y1="20.6" x2="21" y2="20.6" strokeOpacity="0.4" />
    </Base>
  );
}

export function DocumentIcon(p: IconProps) {
  return (
    <Base {...p}>
      <path d="M6 3h8l4 4v14H6z" />
      <polyline points="14 3 14 7 18 7" />
      <line x1="8.5" y1="12" x2="15.5" y2="12" />
      <line x1="8.5" y1="15.5" x2="15.5" y2="15.5" />
      <line x1="8.5" y1="19" x2="13" y2="19" />
    </Base>
  );
}

export function NoteIcon(p: IconProps) {
  return (
    <Base {...p}>
      <path d="M5 4.5h11l3 3v12H5z" />
      <line x1="8.5" y1="9.5" x2="15.5" y2="9.5" />
      <line x1="8.5" y1="13.5" x2="15.5" y2="13.5" />
    </Base>
  );
}

export function TriangleAlertIcon(p: IconProps) {
  return (
    <Base {...p}>
      <path d="M12 3.5 21 20H3z" />
      <line x1="12" y1="10" x2="12" y2="14.5" />
      <circle cx="12" cy="17.2" r="0.9" fill="currentColor" stroke="none" />
    </Base>
  );
}

export function ChevronRightIcon(p: IconProps) {
  return (
    <Base {...p}>
      <polyline points="9 5 16 12 9 19" />
    </Base>
  );
}

export function HourglassIcon(p: IconProps) {
  return (
    <Base {...p}>
      <line x1="6" y1="3" x2="18" y2="3" />
      <line x1="6" y1="21" x2="18" y2="21" />
      <path d="M7 3v3l5 6-5 6v3" />
      <path d="M17 3v3l-5 6 5 6v3" />
    </Base>
  );
}

export function PlayIcon(p: IconProps) {
  return (
    <Base {...p}>
      <polygon points="7 4 20 12 7 20" fill="currentColor" stroke="none" />
    </Base>
  );
}

export function StopIcon(p: IconProps) {
  return (
    <Base {...p}>
      <rect x="6" y="6" width="12" height="12" fill="currentColor" stroke="none" />
    </Base>
  );
}

export function RefreshIcon(p: IconProps) {
  return (
    <Base {...p}>
      <path d="M3.5 9a8.5 8.5 0 0 1 14.7-4.3M20.5 15a8.5 8.5 0 0 1-14.7 4.3" />
      <polyline points="18 3 18 8 13 8" />
      <polyline points="6 21 6 16 11 16" />
    </Base>
  );
}

export function CheckIcon(p: IconProps) {
  return (
    <Base {...p}>
      <polyline points="4 12 10 18 20 6" />
    </Base>
  );
}

export function XIcon(p: IconProps) {
  return (
    <Base {...p}>
      <line x1="6" y1="6" x2="18" y2="18" />
      <line x1="18" y1="6" x2="6" y2="18" />
    </Base>
  );
}
