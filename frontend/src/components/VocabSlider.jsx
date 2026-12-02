// How many vocabulary items to request from the model (5–30).
export default function VocabSlider({ value, onChange }) {
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      <span className="whitespace-nowrap">Vocab</span>
      <input
        type="range"
        min="5"
        max="30"
        step="1"
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-1 w-28 cursor-pointer accent-accent"
        aria-label="Maximum vocabulary items"
      />
      <span className="w-6 text-right tabular-nums text-fg">{value}</span>
    </label>
  );
}
