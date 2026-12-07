import { Search } from 'lucide-react'
import type { RowStatus, Sentiment } from '@/shared/api/types'
import { Button } from '@/shared/ui/Button'

interface ReviewTableToolbarProps {
  searchValue: string
  onSearchChange: (value: string) => void
  sentimentFilter: string
  onSentimentFilterChange: (value: string | undefined) => void
  statusFilter: string
  onStatusFilterChange: (value: string | undefined) => void
  hasFilters: boolean
  onClearFilters: () => void
}

const SENTIMENT_OPTIONS: readonly Sentiment[] = ['Positive', 'Negative', 'Neutral', 'Mixed']
const STATUS_OPTIONS: readonly RowStatus[] = ['Success', 'Failed']

export function ReviewTableToolbar({
  searchValue,
  onSearchChange,
  sentimentFilter,
  onSentimentFilterChange,
  statusFilter,
  onStatusFilterChange,
  hasFilters,
  onClearFilters,
}: ReviewTableToolbarProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 className="text-base font-semibold tracking-tight text-text">Reviews &amp; Evidence</h2>
        <p className="mt-0.5 text-xs text-muted">
          Click or press Enter on any review row to inspect highlighted evidence
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search
            className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted"
            aria-hidden="true"
          />
          <input
            type="search"
            aria-label="Search reviews"
            placeholder="Search ID, business, or text…"
            value={searchValue}
            onChange={(event) => onSearchChange(event.target.value)}
            className="w-56 rounded-lg border border-border bg-surface py-1.5 pr-3 pl-8 text-xs text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
          />
        </div>

        <select
          aria-label="Filter by sentiment"
          value={sentimentFilter}
          onChange={(event) => onSentimentFilterChange(event.target.value || undefined)}
          className="rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
        >
          <option value="">All sentiments</option>
          {SENTIMENT_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(event) => onStatusFilterChange(event.target.value || undefined)}
          className="rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
        >
          <option value="">All statuses</option>
          {STATUS_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>

        {hasFilters ? (
          <Button variant="ghost" size="sm" onClick={onClearFilters}>
            Clear filters
          </Button>
        ) : null}
      </div>
    </div>
  )
}
