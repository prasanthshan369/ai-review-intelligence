import { sentimentCounts } from '@/features/results/selectors'
import type { JobResultsResponse } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Card } from '@/shared/ui/Card'

interface SummaryCardsProps {
  batch: JobResultsResponse
}

function formatShare(count: number, total: number): string {
  if (total <= 0) {
    return '0%'
  }
  const pct = (count / total) * 100
  return Number.isInteger(pct) ? `${pct}%` : `${pct.toFixed(1)}%`
}

export function SummaryCards({ batch }: SummaryCardsProps) {
  const counts = sentimentCounts(batch.results)
  const hasFailures = batch.failed > 0

  return (
    <section
      aria-label="Batch summary"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5"
    >
      <Card padding="sm">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-muted">Total reviews</span>
          <Badge variant="info">Batch</Badge>
        </div>
        <p className="mt-2 text-2xl font-semibold tracking-tight text-text">{batch.total}</p>
      </Card>

      <Card padding="sm">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-muted">Succeeded</span>
          <Badge variant="success">Analyzed</Badge>
        </div>
        <p className="mt-2 text-2xl font-semibold tracking-tight text-text">{batch.succeeded}</p>
      </Card>

      <Card
        padding="sm"
        className={hasFailures ? 'border-danger/40 bg-danger/10' : undefined}
      >
        <div className="flex items-center justify-between gap-2">
          <span className={hasFailures ? 'text-xs font-medium text-danger' : 'text-xs font-medium text-muted'}>
            Failed
          </span>
          <Badge variant={hasFailures ? 'danger' : 'neutral'}>
            {hasFailures ? 'Attention' : 'None'}
          </Badge>
        </div>
        <p
          className={`mt-2 text-2xl font-semibold tracking-tight ${
            hasFailures ? 'text-danger' : 'text-text'
          }`}
        >
          {batch.failed}
        </p>
      </Card>

      <Card padding="sm">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-muted">Positive %</span>
          <Badge variant="positive">{counts.Positive} reviews</Badge>
        </div>
        <p className="mt-2 text-2xl font-semibold tracking-tight text-positive">
          {formatShare(counts.Positive, counts.succeeded)}
        </p>
      </Card>

      <Card padding="sm">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-muted">Negative %</span>
          <Badge variant="negative">{counts.Negative} reviews</Badge>
        </div>
        <p className="mt-2 text-2xl font-semibold tracking-tight text-negative">
          {formatShare(counts.Negative, counts.succeeded)}
        </p>
      </Card>
    </section>
  )
}
