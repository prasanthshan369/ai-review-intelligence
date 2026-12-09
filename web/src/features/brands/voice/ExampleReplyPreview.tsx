import { Sparkles } from 'lucide-react'
import { Badge } from '@/shared/ui/Badge'
import { buildExampleReply, EXAMPLE_REVIEW } from '@/features/brands/voice/voiceOptions'

interface ExampleReplyPreviewProps {
  tone: string
  vocabulary: readonly string[]
  language: string
}

export function ExampleReplyPreview({ tone, vocabulary, language }: ExampleReplyPreviewProps) {
  return (
    <section aria-label="Example reply preview" className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-text">Example reply</h3>
        <Badge variant="info">
          <Sparkles className="h-3 w-3" aria-hidden="true" />
          Example only, not AI generated
        </Badge>
      </div>
      <p className="rounded-lg border border-border px-3 py-2 text-xs text-muted">
        <span className="font-medium text-text">Review:</span> “{EXAMPLE_REVIEW}”
      </p>
      <p className="rounded-lg border border-border bg-brand/10 px-3 py-2 text-sm text-text">
        {buildExampleReply(tone, vocabulary)}
      </p>
      <p className="text-xs text-muted">
        Language: {language.trim() || 'same as the review (auto-detect)'}. Real replies are
        written by the AI for each review and will differ.
      </p>
    </section>
  )
}
