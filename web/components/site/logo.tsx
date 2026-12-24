export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`flex items-center gap-2.5 ${className}`}>
      <svg viewBox="0 0 24 24" className="size-5" aria-hidden>
        <rect x="0.5" y="0.5" width="23" height="23" fill="none" stroke="currentColor" strokeOpacity="0.4" />
        <path d="M6 18 12 5l6 13" fill="none" stroke="currentColor" strokeWidth="1.4" />
        <rect x="10.5" y="13" width="3" height="3" fill="var(--lime)" />
      </svg>
      <span className="text-[15px] font-light tracking-[-0.02em] text-frost">
        agentic<span className="text-slate">/buy</span>
      </span>
    </span>
  );
}
