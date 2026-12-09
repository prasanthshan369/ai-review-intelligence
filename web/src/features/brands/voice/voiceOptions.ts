/** UI presets for the Brand Voice form. Every preset maps onto the existing BrandVoice fields. */

export interface TonePreset {
  label: string
  value: string
  description: string
  opener: string
}

// The first preset is the backend default tone (core/schemas/response.py).
export const TONE_PRESETS: readonly TonePreset[] = [
  {
    label: 'Warm & professional',
    value: 'warm and professional',
    description: 'Friendly but polished. Good for most businesses.',
    opener: 'Thank you so much for your kind words',
  },
  {
    label: 'Friendly',
    value: 'friendly and upbeat',
    description: 'Cheerful and personal, like talking to a regular.',
    opener: 'Wow, thanks a ton',
  },
  {
    label: 'Formal',
    value: 'formal and courteous',
    description: 'Respectful and precise. Suits premium brands.',
    opener: 'We sincerely appreciate your feedback',
  },
  {
    label: 'Casual',
    value: 'casual and relaxed',
    description: 'Short, easy-going replies.',
    opener: 'Thanks for stopping by',
  },
]

export const AUTO_LANGUAGE = '__auto__'
export const OTHER_LANGUAGE = '__other__'

export const LANGUAGE_OPTIONS: readonly string[] = [
  'English',
  'Hindi',
  'Tamil',
  'Telugu',
  'Kannada',
  'Malayalam',
  'Marathi',
  'Bengali',
  'Spanish',
  'French',
  'German',
  'Arabic',
]

export const GUIDELINE_SUGGESTIONS: readonly string[] = [
  'Mention the specific dish, product or staff member the guest praised.',
  'Keep replies under 3 sentences.',
  'Invite the guest to visit again.',
  'For complaints, apologise once and offer a way to contact us.',
  'Never mention discounts or refunds in public replies.',
]

/** Adds a suggestion as its own line unless the guidelines already contain it. */
export function appendGuideline(current: string, suggestion: string): string {
  if (current.includes(suggestion)) {
    return current
  }
  const trimmed = current.trimEnd()
  return trimmed ? `${trimmed}\n${suggestion}` : suggestion
}

export type SimilarityLevel = 'strict' | 'balanced' | 'relaxed'

export interface SimilarityPreset {
  level: SimilarityLevel
  label: string
  /** Form value: '' saves null, so the backend keeps its global default (0.85). */
  value: string
  description: string
}

// A reply is rewritten when its similarity to earlier replies is ABOVE the threshold
// (UniquenessResult.is_unique), so a lower threshold is stricter.
export const SIMILARITY_PRESETS: readonly SimilarityPreset[] = [
  {
    level: 'strict',
    label: 'Strict',
    value: '0.8',
    description: 'Replies must be clearly different from earlier ones. More rewrites.',
  },
  {
    level: 'balanced',
    label: 'Balanced',
    value: '',
    description: 'Recommended. Uses the system default (0.85).',
  },
  {
    level: 'relaxed',
    label: 'Relaxed',
    value: '0.9',
    description: 'Allows replies that are closer to earlier ones. Fewer rewrites.',
  },
]

const DEFAULT_SIMILARITY = 0.85

/** Preset matching a form value exactly, or null for a custom saved value. */
export function similarityPresetFor(value: string): SimilarityPreset | null {
  const clean = value.trim()
  if (!clean) {
    return SIMILARITY_PRESETS[1]
  }
  const numeric = Number(clean)
  if (numeric === DEFAULT_SIMILARITY) {
    return SIMILARITY_PRESETS[1]
  }
  return SIMILARITY_PRESETS.find((preset) => preset.value && Number(preset.value) === numeric) ?? null
}

/** Slider position for any value; custom values sit on the nearest preset. */
export function similaritySliderIndex(value: string): number {
  const numeric = value.trim() ? Number(value) : DEFAULT_SIMILARITY
  if (!Number.isFinite(numeric)) {
    return 1
  }
  const points = SIMILARITY_PRESETS.map((preset) =>
    preset.value ? Number(preset.value) : DEFAULT_SIMILARITY,
  )
  let best = 0
  points.forEach((point, idx) => {
    if (Math.abs(point - numeric) < Math.abs(points[best] - numeric)) {
      best = idx
    }
  })
  return best
}

export const EXAMPLE_REVIEW = 'Loved the biryani and the staff were really friendly!'

/** Static, rule-based sample reply. It never calls the AI model. */
export function buildExampleReply(tone: string, vocabulary: readonly string[]): string {
  const preset = TONE_PRESETS.find((item) => item.value === tone.trim()) ?? TONE_PRESETS[0]
  const team = vocabulary[0] ? `Our ${vocabulary[0]} team` : 'Our team'
  return `${preset.opener}! We're thrilled the biryani hit the spot. ${team} will be happy to hear the service stood out. See you again soon.`
}
