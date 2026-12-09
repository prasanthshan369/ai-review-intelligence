import {
  SIMILARITY_PRESETS,
  similarityPresetFor,
  similaritySliderIndex,
} from '@/features/brands/voice/voiceOptions'

interface SimilarityControlProps {
  value: string
  onChange: (next: string) => void
}

/** Three-step slider over the similarity threshold; custom saved values are kept until moved. */
export function SimilarityControl({ value, onChange }: SimilarityControlProps) {
  const preset = similarityPresetFor(value)
  const index = similaritySliderIndex(value)
  const shown = preset ?? SIMILARITY_PRESETS[index]

  return (
    <div>
      <label htmlFor="voice-similarity-slider" className="block text-xs font-medium text-text">
        Strictness: <span className="font-semibold">{preset ? preset.label : `Custom (${value})`}</span>
      </label>
      <input
        id="voice-similarity-slider"
        type="range"
        min={0}
        max={SIMILARITY_PRESETS.length - 1}
        step={1}
        value={index}
        aria-valuetext={preset ? preset.label : `Custom (${value})`}
        onChange={(event) => onChange(SIMILARITY_PRESETS[Number(event.target.value)].value)}
        className="mt-2 w-full cursor-pointer accent-brand"
      />
      <div className="flex justify-between text-xs text-muted" aria-hidden="true">
        {SIMILARITY_PRESETS.map((item) => (
          <span key={item.level}>{item.label}</span>
        ))}
      </div>
      <p className="mt-1 text-xs text-muted">
        {preset
          ? preset.description
          : `Your saved value is kept (closest to ${shown.label}) until you move the slider.`}{' '}
        Lower = stricter.
      </p>
      <details className="mt-1 text-xs text-muted">
        <summary className="cursor-pointer">Exact value</summary>
        <label htmlFor="voice-threshold-input" className="mt-2 block font-medium text-text">
          Similarity threshold (0–1)
        </label>
        <input
          id="voice-threshold-input"
          type="number"
          step="0.01"
          min="0"
          max="1"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder="Default (0.85)"
          className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
        />
      </details>
    </div>
  )
}
