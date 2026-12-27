interface HUDProps {
  className?: string;
}

/**
 * Heads-up status strip: a thin, always-visible line that keeps the prototype
 * honest about its offline / local-first / synthetic-data nature at all times.
 */
export function HUD({ className = "" }: HUDProps) {
  return (
    <div className={`border-b-[1px] border-[var(--hairline)] bg-[var(--ink)] ${className}`}>
      <div className="mx-auto max-w-[var(--max-width)] px-6 py-2 flex flex-wrap items-center justify-between gap-4 text-[10px] uppercase tracking-wider font-mono text-[var(--muted)]">
        <div className="flex items-center gap-2.5 md:gap-4">
          <span className="flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--acid)]" aria-hidden="true" />
            <span aria-label="local-first">Local-first</span>
          </span>
          <span className="flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--acid)]" aria-hidden="true" />
            <span aria-label="offline">Offline</span>
          </span>
          <span className="flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--acid)]" aria-hidden="true" />
            <span aria-label="synthetic-data">Synthetic data</span>
          </span>
        </div>
        <span className="hidden md:block">AEGIS-CI prototype · not connected to any external system</span>
      </div>
    </div>
  );
}
