import { Info } from 'lucide-react'
import {
  filterPublishingHistory,
  formatDateTime,
  HISTORY_FILTERS,
  MOCK_PUBLISH_NOTICE,
  PUBLISHER_LABEL,
  type HistoryFilter,
} from '@/features/approvals/responseSelectors'
import type { ResponseItem } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { ScrollArea } from '@/shared/ui/ScrollArea'

interface PublishingHistoryTableProps {
  items: readonly ResponseItem[]
  filter: HistoryFilter
  onFilterChange: (filter: HistoryFilter) => void
  onSelect: (item: ResponseItem, triggerEl: HTMLElement) => void
}

const HEADERS = [
  'Review ID',
  'Business',
  'Review',
  'Generated response',
  'Publishing status',
  'Published date & time',
  'Publisher',
  'Details',
]

export function PublishingHistoryTable({
  items,
  filter,
  onFilterChange,
  onSelect,
}: PublishingHistoryTableProps) {
  const rows = filterPublishingHistory(items, filter)
  const hasAnyAttempt = filterPublishingHistory(items, 'All').length > 0

  return (
    <Card padding="sm" className="space-y-4">
      <div
        role="note"
        className="flex items-start gap-2 rounded-lg border border-info/30 bg-info/10 p-3 text-sm text-text"
      >
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-info" aria-hidden="true" />
        <p>{MOCK_PUBLISH_NOTICE}</p>
      </div>

      <div role="group" aria-label="Publishing history filter" className="flex flex-wrap gap-2">
        {HISTORY_FILTERS.map((option) => (
          <Button
            key={option}
            size="sm"
            variant={option === filter ? 'primary' : 'secondary'}
            aria-pressed={option === filter}
            onClick={() => onFilterChange(option)}
          >
            {option}
          </Button>
        ))}
      </div>

      {/* Fixed height (header + 6 rows) so switching filters or an empty result never
          makes the page jump; the empty message is centred in the same area. */}
      <ScrollArea aria-label="Publishing history" className="h-[26rem]">
        <table
          className={`min-w-full divide-y divide-border text-left text-sm ${rows.length === 0 ? 'h-full' : ''}`}
        >
          <thead className="text-xs text-text">
            <tr>
              {HEADERS.map((header) => (
                <th
                  key={header}
                  scope="col"
                  className="sticky top-0 z-10 whitespace-nowrap border-b-2 border-border bg-surface px-4 py-3 font-semibold"
                >
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border bg-surface">
            {rows.length === 0 ? (
              <tr>
                <td
                  colSpan={HEADERS.length}
                  className="px-4 py-10 text-center align-middle text-sm text-muted"
                >
                  {hasAnyAttempt
                    ? `No ${filter.toLowerCase()} publishing records.`
                    : 'No publishing history yet. Approve a reply and use Publish (Mock).'}
                </td>
              </tr>
            ) : (
              rows.map((item) => {
                const published = item.publishing_status === 'Published'
                return (
                  <tr
                    key={item.id}
                    tabIndex={0}
                    aria-label={`Open publishing record for review ${item.review_id}`}
                    onClick={(event) => onSelect(item, event.currentTarget)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault()
                        onSelect(item, event.currentTarget)
                      }
                    }}
                    className="cursor-pointer align-top transition-colors hover:bg-surface-muted focus-visible:bg-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-focus-ring"
                  >
                    <td className="px-4 py-3 font-mono text-sm font-medium text-text">
                      {item.review_id}
                    </td>
                    <td className="px-4 py-3 text-sm text-text">{item.business_name}</td>
                    <td className="px-4 py-3">
                      <p className="line-clamp-2 min-w-48 max-w-xs text-sm text-muted">
                        {item.review.review_text}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="line-clamp-2 min-w-56 max-w-sm text-sm text-text">
                        {item.reply?.generated_response ?? '—'}
                      </p>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <Badge variant={published ? 'success' : 'danger'} className="whitespace-nowrap">
                        {published ? 'Published (Mock)' : 'Failed'}
                      </Badge>
                    </td>
                    {/* Never invent a date: failed attempts have no published_at. */}
                    <td className="whitespace-nowrap px-4 py-3 text-sm text-text">
                      {formatDateTime(item.published_at)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <Badge variant="info" className="whitespace-nowrap">
                        {PUBLISHER_LABEL}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-sm">
                      {published ? (
                        <span className="font-mono text-muted">{item.published_reply_id ?? '—'}</span>
                      ) : (
                        <span className="text-danger">{item.error_details ?? '—'}</span>
                      )}
                    </td>
                  </tr>
                )
              })
            )}
          </tbody>
        </table>
      </ScrollArea>
      <p className="text-xs text-muted">
        {rows.length} {rows.length === 1 ? 'record' : 'records'}
      </p>
    </Card>
  )
}
