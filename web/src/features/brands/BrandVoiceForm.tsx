import { useState, type FormEvent } from 'react'
import { CheckCircle2, Loader2, Save } from 'lucide-react'
import { useBrandVoice, useSaveBrandVoice } from '@/features/brands/useBrandVoice'
import type { BrandVoice } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { CenteredLoader } from '@/shared/ui/CenteredLoader'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'

interface BrandVoiceFormProps {
  brandName: string
}

const DEFAULT_TONE = 'warm and professional'

function splitCommaList(value: string): string[] {
  return value
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
}

function splitLines(value: string): string[] {
  return value
    .split('\n')
    .map((item) => item.trim())
    .filter(Boolean)
}

function BrandVoiceFields({
  brandName,
  initialVoice,
}: {
  brandName: string
  initialVoice: BrandVoice | null
}) {
  const [tone, setTone] = useState(initialVoice?.tone ?? DEFAULT_TONE)
  const [preferredLanguage, setPreferredLanguage] = useState(
    initialVoice?.preferred_language ?? '',
  )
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
  const [vocabulary, setVocabulary] = useState(
    (initialVoice?.preferred_vocabulary ?? []).join(', '),
  )
  const [avoidPhrases, setAvoidPhrases] = useState(
    (initialVoice?.avoid_phrases ?? []).join(', '),
  )
  const [validationError, setValidationError] = useState<string | null>(null)
  const [savedNotice, setSavedNotice] = useState(false)

  const saveMutation = useSaveBrandVoice()

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setSavedNotice(false)

    const cleanTone = tone.trim()
    if (!cleanTone) {
      setValidationError('Tone is required.')
      return
    }

    let parsedThreshold: number | null = null
    const cleanThreshold = similarityThreshold.trim()
    if (cleanThreshold) {
      const numeric = Number(cleanThreshold)
      if (!Number.isFinite(numeric) || numeric < 0 || numeric > 1) {
        setValidationError('Similarity threshold must be between 0.0 and 1.0.')
        return
      }
      parsedThreshold = numeric
    }

    setValidationError(null)
    saveMutation.mutate(
      {
        brand_name: brandName,
        tone: cleanTone,
        communication_guidelines: guidelines.trim() || null,
        response_templates: splitLines(templates),
        preferred_vocabulary: splitCommaList(vocabulary),
        avoid_phrases: splitCommaList(avoidPhrases),
        preferred_language: preferredLanguage.trim() || null,
        similarity_threshold: parsedThreshold,
        auto_approve_positive: autoApprovePositive,
      },
      {
        onSuccess: () => {
          setSavedNotice(true)
        },
      },
    )
  }

  return (
    <Card className="flex flex-col lg:h-full lg:overflow-y-auto">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold tracking-tight text-text">
            Brand Voice (Reply Agent)
          </h2>
          <p className="mt-1 text-xs text-muted">
            Configure tone, communication guidelines, style templates, and uniqueness rules for{' '}
            <strong className="text-text">{brandName}</strong>.
          </p>
        </div>
        <Badge variant={initialVoice ? 'success' : 'neutral'}>
          {initialVoice ? 'Customized' : 'Default voice'}
        </Badge>
      </div>

      <form onSubmit={handleSubmit} className="mt-4 flex flex-1 flex-col gap-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="voice-tone-input" className="block text-xs font-medium text-text">
              Tone
            </label>
            <input
              id="voice-tone-input"
              type="text"
              maxLength={200}
              value={tone}
              onChange={(event) => {
                setTone(event.target.value)
                setSavedNotice(false)
              }}
              placeholder="e.g. warm and professional"
              className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
            />
          </div>

          <div>
            <label htmlFor="voice-lang-input" className="block text-xs font-medium text-text">
              Preferred language (optional)
            </label>
            <input
              id="voice-lang-input"
              type="text"
              maxLength={60}
              value={preferredLanguage}
              onChange={(event) => {
                setPreferredLanguage(event.target.value)
                setSavedNotice(false)
              }}
              placeholder="Auto-match review language"
              className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
            />
          </div>

          <div>
            <label htmlFor="voice-threshold-input" className="block text-xs font-medium text-text">
              Similarity threshold (0–1)
            </label>
            <input
              id="voice-threshold-input"
              type="number"
              step="0.01"
              min="0"
              max="1"
              value={similarityThreshold}
              onChange={(event) => {
                setSimilarityThreshold(event.target.value)
                setSavedNotice(false)
              }}
              placeholder="Default (0.85)"
              className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div>
            <label htmlFor="voice-guidelines-input" className="block text-xs font-medium text-text">
              Communication guidelines (optional)
            </label>
            <textarea
              id="voice-guidelines-input"
              rows={3}
              value={guidelines}
              onChange={(event) => {
                setGuidelines(event.target.value)
                setSavedNotice(false)
              }}
              placeholder="e.g. Mention the specific dish or staff member praised; keep replies under 3 sentences."
              className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
            />
          </div>

          <div>
            <label htmlFor="voice-templates-input" className="block text-xs font-medium text-text">
              Style templates (one per line, optional)
            </label>
            <textarea
              id="voice-templates-input"
              rows={3}
              value={templates}
              onChange={(event) => {
                setTemplates(event.target.value)
                setSavedNotice(false)
              }}
              placeholder="We appreciate you highlighting our team's care..."
              className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="voice-vocab-input" className="block text-xs font-medium text-text">
              Preferred vocabulary (comma-separated)
            </label>
            <input
              id="voice-vocab-input"
              type="text"
              value={vocabulary}
              onChange={(event) => {
                setVocabulary(event.target.value)
                setSavedNotice(false)
              }}
              placeholder="e.g. guest, hospitality, craft"
              className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
            />
          </div>

          <div>
            <label htmlFor="voice-avoid-input" className="block text-xs font-medium text-text">
              Avoid phrases (comma-separated)
            </label>
            <input
              id="voice-avoid-input"
              type="text"
              value={avoidPhrases}
              onChange={(event) => {
                setAvoidPhrases(event.target.value)
                setSavedNotice(false)
              }}
              placeholder="e.g. Thank you for your valuable feedback"
              className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
            />
          </div>
        </div>

        <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-text">
          <input
            type="checkbox"
            checked={autoApprovePositive}
            onChange={(event) => {
              setAutoApprovePositive(event.target.checked)
              setSavedNotice(false)
            }}
            className="h-4 w-4 rounded border-border accent-brand"
          />
          <span>
            Auto-approve routine positive replies (flagged, negative, and mixed still require human
            review)
          </span>
        </label>

        {validationError ? (
          <p role="alert" className="text-xs font-medium text-danger">
            {validationError}
          </p>
        ) : null}

        {saveMutation.isError ? (
          <ErrorMessage error={saveMutation.error} title="Unable to save brand voice" />
        ) : null}

        {savedNotice ? (
          <p role="status" className="flex items-center gap-1.5 text-xs font-medium text-success">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            Saved brand voice for {brandName}.
          </p>
        ) : null}

        <div className="mt-auto flex justify-end pt-2">
          <Button type="submit" disabled={saveMutation.isPending}>
            {saveMutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Save className="h-4 w-4" aria-hidden="true" />
            )}
            Save Brand Voice
          </Button>
        </div>
      </form>
    </Card>
  )
}

export function BrandVoiceForm({ brandName }: BrandVoiceFormProps) {
  const cleanBrand = brandName.trim()
  const voiceQuery = useBrandVoice(cleanBrand)

  if (!cleanBrand) {
    return (
      <Card className="flex h-full min-h-48 items-center justify-center text-center">
        <p className="max-w-xs text-sm text-muted">
          Enter a brand name above to view or customize its reply voice.
        </p>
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

  const formKey = `${cleanBrand}:${voiceQuery.dataUpdatedAt}`
  return <BrandVoiceFields key={formKey} brandName={cleanBrand} initialVoice={voiceQuery.data} />
}

