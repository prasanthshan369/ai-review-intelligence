import { Info } from 'lucide-react'
import type {
  HistoryFilter,
  QueueFilter,
  ResponseCounts,
} from '@/features/approvals/responseSelectors'

export type SummaryTarget =
  | { tab: 'queue'; filter: QueueFilter }
  | { tab: 'history'; filter: HistoryFilter }

interface ResponseSummaryCardsProps {
  counts: ResponseCounts
  active: SummaryTarget
  onSelect: (target: SummaryTarget) => void
}

interface Tile {
  label: string
  value: number
  hint: string
  target: SummaryTarget
  tone: 'text-warning' | 'text-danger' | 'text-success' | 'text-text'
}

function sameTarget(a: SummaryTarget, b: SummaryTarget): boolean {
  return a.tab === b.tab && a.filter === b.filter
}

/** Five actionable counts; each tile opens the matching queue or history filter. */
export function ResponseSummaryCards({ counts, active, onSelect }: ResponseSummaryCardsProps) {
  const failed = counts.publishFailed + counts.generationFailed
  const tiles: Tile[] = [
    {
      label: 'Pending approval',
      value: counts.pending,
      hint: 'Waiting for a reviewer',
      target: { tab: 'queue', filter: 'Pending' },
      tone: counts.pending > 0 ? 'text-warning' : 'text-text',
    },
    {
      label: 'Flagged',
      value: counts.flagged,
      hint: 'Guardrails found a risk',
      target: { tab: 'queue', filter: 'Flagged' },
      tone: counts.flagged > 0 ? 'text-danger' : 'text-text',
    },
    {
      label: 'Approved',
      value: counts.approved,
      hint: 'Ready to publish',
      target: { tab: 'queue', filter: 'Approved' },
      tone: 'text-text',
    },
    {
      label: 'Published (Mock)',
      value: counts.published,
      hint: 'Recorded by Mock GBP',
      target: { tab: 'history', filter: 'Published' },
      tone: counts.published > 0 ? 'text-success' : 'text-text',
    },
    {
      label: 'Failed',
      value: failed,
      hint: `${counts.publishFailed} publish · ${counts.generationFailed} generation`,
      // Generation failures have no reply, so they are listed under the queue's "All".
      target:
        counts.publishFailed > 0 || counts.generationFailed === 0
          ? { tab: 'history', filter: 'Failed' }
          : { tab: 'queue', filter: 'All' },
      tone: failed > 0 ? 'text-danger' : 'text-text',
    },
  ]

  return (
    <section aria-label="Response summary" className="space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <p className="inline-flex items-center rounded-full border border-brand/15 bg-brand/5 px-2.5 py-0.5 font-medium text-text">
          {counts.total} {counts.total === 1 ? 'response' : 'responses'} · {counts.rejected}{' '}
          rejected
        </p>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-info/25 bg-info/10 px-2.5 py-0.5 font-medium text-info">
          <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          Click a tile to filter · Click a row to review &amp; approve
        </span>
      </div>
      {/* One navy dashboard strip. The selected tile is inverted (the page's other colour)
          so it stands out; the rest stay calm navy. */}
      <div className="grid grid-cols-2 gap-1.5 rounded-xl border border-border bg-surface p-1.5 sm:grid-cols-3 lg:grid-cols-5">
        {tiles.map((tile) => {
          const isActive = sameTarget(tile.target, active)
          return (
            <button
              key={tile.label}
              type="button"
              aria-pressed={isActive}
              onClick={() => onSelect(tile.target)}
              className={[
                'rounded-lg px-4 py-3 text-left transition-colors',
                'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring',
                isActive ? 'tile-active' : 'hover:bg-surface-muted',
              ].join(' ')}
            >
              <span className="text-sm font-medium text-muted">{tile.label}</span>
              <p
                className={`mt-1 text-2xl font-semibold tracking-tight ${tile.tone}`}
              >
                {tile.value}
              </p>
              <span className="mt-1 block text-xs text-muted">{tile.hint}</span>
            </button>
          )
        })}
      </div>
    </section>
  )
}
