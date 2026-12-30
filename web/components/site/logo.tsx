/** A bag drawn with dots: the landing page figure in miniature. */
export function Logo({ className = "" }: { className?: string }) {
  const body = [
    [5, 9], [8.5, 9], [12, 9], [15.5, 9], [19, 9],
    [4.6, 12.7], [19.4, 12.7], [4.3, 16.4], [19.7, 16.4],
    [4, 20], [8, 20], [12, 20], [16, 20], [20, 20],
  ];
  const handle = [[8.7, 5.4], [12, 3.6], [15.3, 5.4]];
  return (
    <span className={`flex items-center gap-2.5 ${className}`}>
      <svg viewBox="0 0 24 24" className="size-6" aria-hidden>
        {body.map(([x, y]) => (
          <circle key={`${x}-${y}`} cx={x} cy={y} r="1.25" fill="var(--strong)" />
        ))}
        {handle.map(([x, y]) => (
          <circle key={`${x}-${y}`} cx={x} cy={y} r="1.25" fill="var(--action)" />
        ))}
      </svg>
      <span className="font-heading text-lg font-medium tracking-[-0.01em] text-strong">Agentic Buy</span>
    </span>
  );
}
