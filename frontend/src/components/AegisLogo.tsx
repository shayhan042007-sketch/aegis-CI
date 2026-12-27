interface AegisLogoProps {
  size?: "sm" | "md" | "lg";
  variant?: "light-bg" | "dark-bg";
  showText?: boolean;
}

export function AegisLogo({
  size = "md",
  variant = "light-bg",
  showText = true,
}: AegisLogoProps) {
  const imgSizes = {
    sm: "h-9 w-9",
    md: "h-11 w-11",
    lg: "h-16 w-16",
  };

  return (
    <div className="flex items-center gap-3">
      <div
        className={`shrink-0 overflow-hidden rounded-xl border bg-white p-1 shadow-sm ${
          variant === "dark-bg" ? "border-white/20" : "border-emerald-900/15"
        }`}
      >
        <img
          src="/aegis-logo.jpg"
          alt="AEGIS-CI Official Logo"
          className={`${imgSizes[size]} object-contain`}
        />
      </div>
      {showText && (
        <div className="min-w-0">
          <div
            className={`truncate font-bold tracking-tight ${
              size === "lg" ? "text-xl" : "text-base"
            } ${variant === "dark-bg" ? "text-white" : "text-ink-900"}`}
          >
            AEGIS-CI
          </div>
          <div
            className={`truncate text-[11px] font-medium ${
              variant === "dark-bg" ? "text-emerald-200/80" : "text-ink-500"
            }`}
          >
            Cyber Intelligence Workbench
          </div>
        </div>
      )}
    </div>
  );
}
