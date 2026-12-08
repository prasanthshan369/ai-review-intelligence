import { highlightSegments } from '@/features/results/evidenceHighlight'
import { SENTIMENT_BADGE_VARIANTS } from '@/features/results/sentimentMeta'
import type { AttributeSentiment } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'

interface EvidenceAttributeCardProps {
  attr: AttributeSentiment
  reviewText: string
  isFocused: boolean
  onToggleFocus: () => void
}

export function EvidenceAttributeCard({
  attr,
  reviewText,
  isFocused,
  onToggleFocus,
}: EvidenceAttributeCardProps) {
  const matchedVerbatim = highlightSegments(reviewText, attr.evidence).some((seg) => seg.match)

  return (
    <Card
      padding="sm"
      className={isFocused ? 'ring-2 ring-surface ring-offset-2 ring-offset-bg' : undefined}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-text">{attr.attribute}</span>
            {attr.is_new ? <Badge variant="info">New</Badge> : null}
          </div>
          <p className="mt-0.5 text-xs text-muted">
            {attr.attribute_category}
            {attr.parent_attribute ? ` · Parent: ${attr.parent_attribute}` : ''}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <Badge variant={SENTIMENT_BADGE_VARIANTS[attr.sentiment]}>{attr.sentiment}</Badge>
          <Badge variant="neutral">{Math.round(attr.confidence * 100)}%</Badge>
        </div>
      </div>

      <p className="mt-2 text-sm text-text">{attr.customer_feedback}</p>

      <div className="mt-2 rounded-lg border border-border bg-surface-muted px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-medium text-muted">Evidence quote</span>
          <div className="flex items-center gap-2">
            {!matchedVerbatim ? (
              <Badge variant="warning" className="px-2 py-0.5">
                not found verbatim
              </Badge>
            ) : (
              <Button variant="ghost" size="sm" onClick={onToggleFocus}>
                {isFocused ? 'Show all' : 'Focus quote'}
              </Button>
            )}
          </div>
        </div>
        <blockquote className="mt-1 italic text-text">“{attr.evidence}”</blockquote>
      </div>

      {attr.recommended_improvement_area ? (
        <p className="mt-2 text-xs text-muted">
          <span className="font-medium text-text">Improvement area:</span>{' '}
          {attr.recommended_improvement_area}
        </p>
      ) : null}
    </Card>
  )
}
