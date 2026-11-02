/**
 * 行星齿轮 line-art mark — 唯一齿轮 source of truth.
 *
 * 用于 EmptyState 大图水印、Sidebar header / 角落水印, favicon 单独 inline 在 index.html.
 * spin=true 让整个齿组按 spinDuration 秒/圈匀速自转 (默认 48s, 肉眼几乎不动是有意为之 —
 * editorial 风需要克制).
 */
import type { CSSProperties } from "react";

interface Props {
  size?: number;
  spin?: boolean;
  spinDuration?: number;
  opacity?: number;
  strokeColor?: string;
  strokeWidth?: number;
  className?: string;
}

export function PlanetGearMark({
  size = 200,
  spin = false,
  spinDuration,
  opacity = 1,
  strokeColor = "#1B2845",
  strokeWidth = 1.2,
  className = "",
}: Props) {
  const groupStyle: CSSProperties = {
    transformOrigin: "100px 100px",
    ...(spin && spinDuration ? { animationDuration: `${spinDuration}s` } : {}),
  };

  return (
    <svg
      viewBox="0 0 200 200"
      width={size}
      height={size}
      fill="none"
      stroke={strokeColor}
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ opacity }}
      className={className}
      aria-hidden="true"
    >
      <circle cx="100" cy="100" r="94" />
      <circle cx="100" cy="100" r="91" strokeOpacity="0.4" />

      <g
        className={spin ? "gear-spin" : undefined}
        style={groupStyle}
      >
        {Array.from({ length: 24 }).map((_, i) => (
          <line
            key={`ring-${i}`}
            x1="100"
            y1="10"
            x2="100"
            y2="22"
            transform={`rotate(${i * 15} 100 100)`}
          />
        ))}

        <circle cx="100" cy="100" r="22" />
        {Array.from({ length: 12 }).map((_, i) => (
          <line
            key={`sun-${i}`}
            x1="100"
            y1="74"
            x2="100"
            y2="80"
            transform={`rotate(${i * 30} 100 100)`}
          />
        ))}
        <circle cx="100" cy="100" r="4" fill={strokeColor} stroke="none" />

        {[0, 120, 240].map((deg) => (
          <line
            key={`spoke-${deg}`}
            x1="100"
            y1="100"
            x2="100"
            y2="44"
            transform={`rotate(${deg} 100 100)`}
            strokeOpacity="0.35"
          />
        ))}

        {[0, 120, 240].map((deg) => (
          <g key={`planet-${deg}`} transform={`rotate(${deg} 100 100) translate(0 -56)`}>
            <circle cx="100" cy="100" r="14" />
            {Array.from({ length: 10 }).map((_, i) => (
              <line
                key={`p-tooth-${i}`}
                x1="100"
                y1="84"
                x2="100"
                y2="88"
                transform={`rotate(${i * 36} 100 100)`}
              />
            ))}
            <circle cx="100" cy="100" r="3" />
          </g>
        ))}
      </g>
    </svg>
  );
}
