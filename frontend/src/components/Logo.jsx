// Yomi mark: three stacked strokes in the EN / JA / ES language colors —
// "three languages, one tool," also reading as lines of text. The hues are
// brand constants, so the mark looks identical in light and dark.
export default function Logo({ size = 28, withWordmark = false, className = "" }) {
  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 48 48"
        role="img"
        aria-label="Yomi"
        fill="none"
      >
        <rect x="11" y="30" width="26" height="6" rx="3" fill="#3b82f6" />
        <rect x="11" y="21" width="19" height="6" rx="3" fill="#f43f5e" />
        <rect x="11" y="12" width="12" height="6" rx="3" fill="#f59e0b" />
      </svg>
      {withWordmark && (
        <span className="font-display text-xl font-bold tracking-tight text-fg">
          Yomi
        </span>
      )}
    </span>
  );
}
