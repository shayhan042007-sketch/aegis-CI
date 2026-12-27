interface WordmarkProps {
  className?: string;
  size?: number;
  color?: string;
}

/**
 * Hero wordmark: "AEGIS" rendered in Permanent Marker.
 * Per the naming rules, the short form "AEGIS" appears only inside the hero
 * wordmark; everywhere else the full name "AEGIS-CI" is used.
 */
export function Wordmark({
  className = "",
  size = 52,
  color = "#0B261B",
}: WordmarkProps) {
  const height = Math.round(size * 1.25);
  const width = Math.round(size * 3.6);
  return (
    <svg
      className={className}
      width={width}
      height={height}
      viewBox="0 0 260 72"
      role="img"
      aria-label="AEGIS"
      style={{ fontFamily: "var(--font-display)" }}
    >
      <text
        x="0"
        y="50%"
        dominantBaseline="central"
        textAnchor="start"
        fontSize={size}
        letterSpacing="0.06em"
        fill={color}
        style={{ fontFamily: "var(--font-display)" }}
      >
        AEGIS
      </text>
    </svg>
  );
}
