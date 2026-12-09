import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Loader2, MessageSquareReply, Save } from 'lucide-react'
import { useBrandVoice, useSaveBrandVoice } from '@/features/brands/useBrandVoice'
import { ChipListInput } from '@/features/brands/voice/ChipListInput'
import { ExampleReplyPreview } from '@/features/brands/voice/ExampleReplyPreview'
import { SimilarityControl } from '@/features/brands/voice/SimilarityControl'
import {
  appendGuideline,
  AUTO_LANGUAGE,
  GUIDELINE_SUGGESTIONS,
  LANGUAGE_OPTIONS,
  OTHER_LANGUAGE,
  TONE_PRESETS,
} from '@/features/brands/voice/voiceOptions'
import type { BrandVoice } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { CenteredLoader } from '@/shared/ui/CenteredLoader'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { Toast } from '@/shared/ui/Toast'

interface BrandVoiceFormProps {
  brandName: string
  /** Reports unsaved edits so the page can confirm before switching brand or tab. */
  onDirtyChange?: (isDirty: boolean) => void
}

const DEFAULT_TONE = 'warm and professional'

const FIELD_CLASS =
  'w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring'

function splitLines(value: string): string[] {
  return value
    .split('\n')
    .map((item) => item.trim())
    .filter(Boolean)
}

const CUSTOM_TONE = '__custom__'
const LABEL = 'block text-xs font-medium text-text'
const SECTION_HEADING = 'text-sm font-semibold text-text'

function isTonePreset(tone: string): boolean {
  return TONE_PRESETS.some((preset) => preset.value === tone.trim())
}

function BrandVoiceFields({
  brandName,
  initialVoice,
  onDirtyChange,
}: {
  brandName: string
  initialVoice: BrandVoice | null
  onDirtyChange?: (isDirty: boolean) => void
}) {
  const [tone, setTone] = useState(initialVoice?.tone ?? DEFAULT_TONE)
  const [isCustomTone, setIsCustomTone] = useState(!isTonePreset(initialVoice?.tone ?? DEFAULT_TONE))
  const [preferredLanguage, setPreferredLanguage] = useState(
    initialVoice?.preferred_language ?? '',
  )
  const [isOtherLanguage, setIsOtherLanguage] = useState(() => {
    const saved = initialVoice?.preferred_language?.trim() ?? ''
    return Boolean(saved) && !LANGUAGE_OPTIONS.includes(saved)
  })
  const [similarityThreshold, setSimilarityThreshold] = useState(
    initialVoice?.similarity_threshold !== null &&
      initialVoice?.similarity_threshold !== undefined
      ? String(initialVoice.similarity_threshold)
      : '',
  )
  const [autoApprovePositive, setAutoApprovePositive] = useState(
    Boolean(initialVoice?.auto_approve_positive),
  )
  const [guidelines, setGuidelines] = useState(initialVoice?.communication_guidelines ?? '')
  const [templates, setTemplates] = useState(
    (initialVoice?.response_templates ?? []).join('\n'),
  )
  const [vocabulary, setVocabulary] = useState<string[]>([
    ...(initialVoice?.preferred_vocabulary ?? []),
  ])
  const [avoidPhrases, setAvoidPhrases] = useState<string[]>([
    ...(initialVoice?.avoid_phrases ?? []),
  ])
  const [validationError, setValidationError] = useState<string | null>(null)
  const [showSavedToast, setShowSavedToast] = useState(false)
  const dismissToast = useCallback(() => setShowSavedToast(false), [])

  const formSnapshot = JSON.stringify([
    tone,
    preferredLanguage,
    similarityThreshold,
    autoApprovePositive,
    guidelines,
    templates,
    vocabulary,
    avoidPhrases,
  ])
  // Last saved (or loaded) field values; Save stays disabled until something differs.
  const [savedSnapshot, setSavedSnapshot] = useState(formSnapshot)
  const isDirty = formSnapshot !== savedSnapshot

  useEffect(() => {
    onDirtyChange?.(isDirty)
  }, [isDirty, onDirtyChange])

  useEffect(() => () => onDirtyChange?.(false), [onDirtyChange])

  useEffect(() => {
    if (!isDirty) {
      return
    }
    function warnBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault()
    }
    window.addEventListener('beforeunload', warnBeforeUnload)
    return () => window.removeEventListener('beforeunload', warnBeforeUnload)
  }, [isDirty])

  const saveMutation = useSaveBrandVoice()

  let languageSelectValue = preferredLanguage.trim() || AUTO_LANGUAGE
  if (isOtherLanguage) {
    languageSelectValue = OTHER_LANGUAGE
  }

  function handleToneSelect(next: string) {
    setIsCustomTone(next === CUSTOM_TONE)
    if (next !== CUSTOM_TONE) {
      setTone(next)
    }
  }

  function handleLanguageSelect(next: string) {
    setIsOtherLanguage(next === OTHER_LANGUAGE)
    if (next === AUTO_LANGUAGE) {
      setPreferredLanguage('')
    } else if (next !== OTHER_LANGUAGE) {
      setPreferredLanguage(next)
    }
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()

    const cleanTone = tone.trim()
    if (!cleanTone) {
      setValidationError('Tone is required.')
      return
    }

    let parsedThreshold: number | null = null
    const cleanThreshold = similarityThreshold.trim()
    if (cleanThreshold) {
      const numeric = Number(cleanThreshold)
      if (!Number.isFinite(numeric) || numeric <= 0 || numeric > 1) {
        setValidationError('Similarity threshold must be above 0 and at most 1.')
        return
      }
      parsedThreshold = numeric
    }

    setValidationError(null)
    const submittedSnapshot = formSnapshot
    saveMutation.mutate(
      {
        brand_name: brandName,
        tone: cleanTone,
        communication_guidelines: guidelines.trim() || null,
        response_templates: splitLines(templates),
        preferred_vocabulary: vocabulary,
        avoid_phrases: avoidPhrases,
        preferred_language: preferredLanguage.trim() || null,
        similarity_threshold: parsedThreshold,
        auto_approve_positive: autoApprovePositive,
      },
      {
        onSuccess: () => {
          setSavedSnapshot(submittedSnapshot)
          setShowSavedToast(true)
        },
      },
    )
  }

  const toneSelectValue = isCustomTone ? CUSTOM_TONE : tone.trim()

  return (
    <Card padding="none">
      <form onSubmit={handleSubmit}>
        <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border px-5 py-4">
          <div>
            <h2 className="text-base font-semibold tracking-tight text-text">
              Brand Voice (Reply Agent)
            </h2>
            <p className="mt-0.5 text-xs text-muted">
              How the AI should sound when it replies to reviews for{' '}
              <strong className="text-text">{brandName}</strong>.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {isDirty ? <Badge variant="warning">Unsaved changes</Badge> : null}
            <Badge variant={initialVoice ? 'success' : 'neutral'}>
              {initialVoice ? 'Customized' : 'Default voice'}
            </Badge>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-x-8 gap-y-4 px-5 py-4 lg:grid-cols-2">
          <div className="space-y-4">
          <section className="space-y-3">
            <h3 className={SECTION_HEADING}>Voice</h3>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="voice-tone-select" className={LABEL}>
                  Tone
                </label>
                <select
                  id="voice-tone-select"
                  value={toneSelectValue}
                  onChange={(event) => handleToneSelect(event.target.value)}
                  className={`mt-1 ${FIELD_CLASS}`}
                >
                  {TONE_PRESETS.map((preset) => (
                    <option key={preset.value} value={preset.value}>
                      {preset.label}
                    </option>
                  ))}
                  <option value={CUSTOM_TONE}>Custom…</option>
                </select>
                {isCustomTone ? (
                  <input
                    id="voice-tone-input"
                    aria-label="Custom tone"
                    type="text"
                    maxLength={200}
                    value={tone}
                    onChange={(event) => setTone(event.target.value)}
                    placeholder="e.g. playful but respectful"
                    className={`mt-2 ${FIELD_CLASS}`}
                  />
                ) : null}
              </div>

              <div>
                <label htmlFor="voice-lang-select" className={LABEL}>
                  Reply language
                </label>
                <select
                  id="voice-lang-select"
                  value={languageSelectValue}
                  onChange={(event) => handleLanguageSelect(event.target.value)}
                  className={`mt-1 ${FIELD_CLASS}`}
                >
                  <option value={AUTO_LANGUAGE}>Auto-detect (same as the review)</option>
                  {LANGUAGE_OPTIONS.map((language) => (
                    <option key={language} value={language}>
                      {language}
                    </option>
                  ))}
                  <option value={OTHER_LANGUAGE}>Other…</option>
                </select>
                {isOtherLanguage ? (
                  <input
                    id="voice-lang-input"
                    aria-label="Other language"
                    type="text"
                    maxLength={60}
                    value={preferredLanguage}
                    onChange={(event) => setPreferredLanguage(event.target.value)}
                    placeholder="Type a language"
                    className={`mt-2 ${FIELD_CLASS}`}
                  />
                ) : null}
              </div>
            </div>

            <div>
              <label htmlFor="voice-guidelines-input" className={LABEL}>
                Communication guidelines (optional)
              </label>
              <textarea
                id="voice-guidelines-input"
                rows={2}
                value={guidelines}
                onChange={(event) => setGuidelines(event.target.value)}
                placeholder="e.g. Keep replies under 3 sentences."
                className={`mt-1 ${FIELD_CLASS}`}
              />
              <div className="mt-2 flex flex-wrap gap-1.5" aria-label="Suggested guidelines">
                {GUIDELINE_SUGGESTIONS.filter((suggestion) => !guidelines.includes(suggestion)).map(
                  (suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      onClick={() =>
                        setGuidelines((current) => appendGuideline(current, suggestion))
                      }
                      className="rounded-full border border-border px-2.5 py-0.5 text-left text-xs text-muted hover:bg-brand/10 hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
                    >
                      + {suggestion}
                    </button>
                  ),
                )}
              </div>
            </div>
          </section>

          <section className="space-y-3 border-t border-border pt-4">
            <h3 className={SECTION_HEADING}>Reply style</h3>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <ChipListInput
                id="voice-vocab-input"
                label="Preferred words"
                hint="Words the AI should like to use."
                placeholder="e.g. guest, then Enter"
                values={vocabulary}
                onChange={setVocabulary}
              />
              <ChipListInput
                id="voice-avoid-input"
                label="Phrases to avoid"
                hint="The AI will never use these."
                placeholder="e.g. valued feedback, then Enter"
                values={avoidPhrases}
                onChange={setAvoidPhrases}
              />
            </div>
            <div>
              <label htmlFor="voice-templates-input" className={LABEL}>
                Style examples (one per line, optional)
              </label>
              <p className="text-xs text-muted">Style guidance only, never copied.</p>
              <textarea
                id="voice-templates-input"
                rows={2}
                value={templates}
                onChange={(event) => setTemplates(event.target.value)}
                placeholder="e.g. We loved hearing the team made your evening special!"
                className={`mt-1 ${FIELD_CLASS}`}
              />
            </div>
          </section>

          </div>

          <div className="space-y-4 border-t border-border pt-4 lg:border-t-0 lg:border-l lg:pt-0 lg:pl-8">
            <div className="space-y-2">
              <h3 className={SECTION_HEADING}>Reply uniqueness</h3>
              <SimilarityControl value={similarityThreshold} onChange={setSimilarityThreshold} />
            </div>
            <div className="space-y-2 border-t border-border pt-4">
              <h3 className={SECTION_HEADING}>Auto approval</h3>
              <div className="flex items-start gap-3">
                <button
                  type="button"
                  role="switch"
                  id="voice-auto-approve-switch"
                  aria-checked={autoApprovePositive}
                  aria-describedby="voice-auto-approve-hint"
                  onClick={() => setAutoApprovePositive((current) => !current)}
                  className={[
                    'relative mt-0.5 inline-flex h-5 w-9 shrink-0 items-center rounded-full border border-border transition-colors',
                    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring',
                    autoApprovePositive ? 'bg-brand' : 'bg-muted/30',
                  ].join(' ')}
                >
                  <span
                    aria-hidden="true"
                    className={[
                      'inline-block h-3.5 w-3.5 rounded-full transition-transform',
                      autoApprovePositive
                        ? 'translate-x-4 bg-brand-foreground'
                        : 'translate-x-0.5 bg-text',
                    ].join(' ')}
                  />
                </button>
                <div>
                  <label
                    htmlFor="voice-auto-approve-switch"
                    className="block cursor-pointer text-xs font-medium text-text"
                  >
                    Auto-approve routine positive replies
                  </label>
                  <p id="voice-auto-approve-hint" className="text-xs text-muted">
                    Flagged, negative and mixed replies still need human review.
                  </p>
                </div>
              </div>
            </div>

          <div className="border-t border-border pt-4">
            <ExampleReplyPreview
              tone={tone}
              vocabulary={vocabulary}
              language={preferredLanguage}
            />
          </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-5 py-3">
          <div className="min-w-0 flex-1">
            {validationError ? (
              <p role="alert" className="text-xs font-medium text-danger">
                {validationError}
              </p>
            ) : (
              <p className="text-xs text-muted">
                {isDirty ? 'You have unsaved changes.' : 'All changes saved.'}
              </p>
            )}
            {saveMutation.isError ? (
              <ErrorMessage error={saveMutation.error} title="Unable to save brand voice" />
            ) : null}
          </div>
          <Button type="submit" disabled={!isDirty || saveMutation.isPending}>
            {saveMutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Save className="h-4 w-4" aria-hidden="true" />
            )}
            Save Brand Voice
          </Button>
        </div>
      </form>

      {showSavedToast ? <Toast message="Saved" onDismiss={dismissToast} /> : null}
    </Card>
  )
}

export function BrandVoiceForm({ brandName, onDirtyChange }: BrandVoiceFormProps) {
  const cleanBrand = brandName.trim()
  const voiceQuery = useBrandVoice(cleanBrand)

  if (!cleanBrand) {
    return (
      <Card className="flex h-full min-h-64 items-center justify-center text-center">
        <div className="flex max-w-sm flex-col items-center gap-2.5">
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-brand/10 text-brand">
            <MessageSquareReply className="h-5 w-5" aria-hidden="true" />
          </span>
          <h2 className="text-sm font-semibold text-text">No brand selected</h2>
          <p className="text-xs leading-relaxed text-muted">
            Select or add a brand above to view or customize its reply voice.
          </p>
        </div>
      </Card>
    )
  }

  if (voiceQuery.isPending) {
    return (
      <div className="flex h-full min-h-48 items-center justify-center">
        <CenteredLoader contained label="Loading brand voice…" ariaLabel="Loading brand voice" />
      </div>
    )
  }

  if (voiceQuery.isError) {
    return (
      <Card className="flex h-full items-center justify-center">
        <div className="w-full">
          <ErrorMessage error={voiceQuery.error} title="Unable to load brand voice" />
        </div>
      </Card>
    )
  }

  return (
    <BrandVoiceFields
      key={cleanBrand}
      brandName={cleanBrand}
      initialVoice={voiceQuery.data}
      onDirtyChange={onDirtyChange}
    />
  )
}

