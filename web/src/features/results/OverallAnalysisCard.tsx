import { SENTIMENT_BADGE_VARIANTS } from '@/features/results/sentimentMeta'
import type { ReviewAnalysis } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Card } from '@/shared/ui/Card'

interface OverallAnalysisCardProps {
  analysis: ReviewAnalysis
}

function AspectList({ label, items }: { label: string; items: readonly string[] }) {
  return (
    <div>
      <dt className="text-xs font-medium text-muted">{label}</dt>
      <dd className="mt-1 flex flex-wrap gap-1.5">
        {items.length > 0 ? (
          items.map((item) => (
            <Badge key={item} variant="neutral" className="px-2 py-0.5">
              {item}
            </Badge>
          ))
        ) : (
          <span className="text-xs text-muted">None</span>
        )}
      </dd>
    </div>
  )
}

export function OverallAnalysisCard({ analysis }: OverallAnalysisCardProps) {
  return (
    <Card padding="sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
        <h3 className="text-sm font-semibold text-text">Overall Analysis</h3>
        <div className="flex items-center gap-2">
          <Badge variant={SENTIMENT_BADGE_VARIANTS[analysis.overall_sentiment]}>
            {analysis.overall_sentiment}
          </Badge>
          <Badge variant="neutral">
            {Math.round(analysis.overall_confidence * 100)}% confidence
          </Badge>
        </div>
      </div>

      <dl className="mt-3 space-y-3 text-sm">
        <div>
          <dt className="text-xs font-medium text-muted">Customer experience</dt>
          <dd className="mt-0.5 text-text">{analysis.customer_experience}</dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-muted">Customer intent</dt>
          <dd className="mt-0.5 text-text">{analysis.customer_intent}</dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-muted">AI analysis</dt>
          <dd className="mt-0.5 text-text">{analysis.ai_analysis}</dd>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <AspectList label="Key topics" items={analysis.key_topics} />
          <AspectList label="Complaint categories" items={analysis.complaint_categories} />
          <AspectList label="Positive aspects" items={analysis.positive_aspects} />
          <AspectList label="Negative aspects" items={analysis.negative_aspects} />
        </div>
      </dl>
    </Card>
  )
}
