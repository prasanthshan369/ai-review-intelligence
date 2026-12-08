import { useCallback, useMemo, useRef, useState } from 'react'
import { Loader2 } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import { ApprovalQueueTable } from '@/features/approvals/ApprovalQueueTable'
import { PublishingHistoryTable } from '@/features/approvals/PublishingHistoryTable'
import { ResponseDrawer } from '@/features/approvals/ResponseDrawer'
import { ResponseExcelButton } from '@/features/approvals/ResponseExcelButton'
import {
  ResponseSummaryCards,
  type SummaryTarget,
} from '@/features/approvals/ResponseSummaryCards'
import {
  computeResponseCounts,
  type HistoryFilter,
  type QueueFilter,
} from '@/features/approvals/responseSelectors'
import { useResponseJob, useResponses } from '@/features/approvals/useResponses'
import { RESPONSE_LIST_LIMIT } from '@/shared/api/responses'
import type { ResponseItem } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Card } from '@/shared/ui/Card'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { RetryableError } from '@/shared/ui/RetryableError'

function JobProgress({ jobId }: { jobId: string }) {
  const jobQuery = useResponseJob(jobId)
  if (jobQuery.isError) {
    return <ErrorMessage title="Unable to load reply job" error={jobQuery.error} />
  }
  const job = jobQuery.data
  if (!job || job.status === 'pending' || job.status === 'running') {
    return (
      <Card padding="sm" className="flex items-center gap-3" role="status">
        <Loader2 className="h-4 w-4 animate-spin text-brand" aria-hidden="true" />
        <span className="text-sm text-text">
          Generating replies{job ? ` for ${job.total} reviews` : ''}…
        </span>
      </Card>
    )
  }
  if (job.status === 'failed') {
    return (
      <ErrorMessage
        title="Reply generation failed"
        error={{ message: job.error ?? 'The reply job failed without details.' }}
      />
    )
  }
  return null
}

type Tab = 'queue' | 'history'

const TABS: ReadonlyArray<{ id: Tab; label: string }> = [
  { id: 'queue', label: 'Approval queue' },
  { id: 'history', label: 'Publishing history' },
]

export function ResponsesPage() {
  const [searchParams] = useSearchParams()
  const jobId = searchParams.get('job')?.trim() || null
  const [tab, setTab] = useState<Tab>('queue')
  const [filter, setFilter] = useState<QueueFilter>('Pending')
  const [historyFilter, setHistoryFilter] = useState<HistoryFilter>('All')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const returnFocusRef = useRef<HTMLElement | null>(null)

  const jobQuery = useResponseJob(jobId)
  const jobReady = !jobId || jobQuery.data?.status === 'completed'
  const responsesQuery = useResponses(jobId, jobReady)
  const items = useMemo(() => responsesQuery.data ?? [], [responsesQuery.data])
  const counts = useMemo(() => computeResponseCounts(items), [items])
  const selected = items.find((item) => item.id === selectedId) ?? null

  const handleSummarySelect = useCallback((target: SummaryTarget) => {
    setTab(target.tab)
    if (target.tab === 'queue') {
      setFilter(target.filter)
    } else {
      setHistoryFilter(target.filter)
    }
  }, [])

  const handleSelect = useCallback((item: ResponseItem, triggerEl: HTMLElement) => {
    returnFocusRef.current = triggerEl
    setSelectedId(item.id)
  }, [])

  const handleClose = useCallback(() => {
    setSelectedId(null)
    window.requestAnimationFrame(() => returnFocusRef.current?.focus())
  }, [])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="page-title text-xl font-semibold tracking-tight text-text">
            Review Response Intelligence Agent
          </h1>
          <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted">
            {jobId ? (
              <>
                Reply job{' '}
                <code title={jobId} className="rounded bg-surface-muted px-1.5 py-0.5 font-mono text-text">
                  {jobId.slice(0, 8)}
                </code>
                <Link to="/responses" className="text-brand underline-offset-2 hover:underline">
                  Show all responses
                </Link>
              </>
            ) : (
              'All generated responses'
            )}
            <Badge variant="info" className="px-2 py-0.5">
              GBP publishing: Mock
            </Badge>
          </p>
        </div>
        {jobId && jobReady ? <ResponseExcelButton jobId={jobId} /> : null}
      </div>

      {jobId ? <JobProgress jobId={jobId} /> : null}

      {!jobReady ? null : responsesQuery.isPending ? (
        <Card padding="sm" className="animate-pulse text-sm text-muted" aria-label="Loading responses">
          Loading responses…
        </Card>
      ) : responsesQuery.isError ? (
        <RetryableError
          error={responsesQuery.error}
          title="Unable to load responses"
          onRetry={() => {
            void responsesQuery.refetch()
          }}
        />
      ) : (
        <>
          <ResponseSummaryCards
            counts={counts}
            active={tab === 'queue' ? { tab, filter } : { tab, filter: historyFilter }}
            onSelect={handleSummarySelect}
          />
          {items.length >= RESPONSE_LIST_LIMIT ? (
            <p className="text-xs text-warning">
              Showing the first {RESPONSE_LIST_LIMIT} responses; counts cover only these.
            </p>
          ) : null}
          {/* Tabs sit in the panel's own navy header band so tabs and content read as one unit. */}
          <div>
            <div
              role="tablist"
              aria-label="Response views"
              className="flex gap-1 rounded-t-xl border border-b-0 border-border bg-surface px-3 pt-2"
            >
              {TABS.map((option) => (
                <button
                  key={option.id}
                  type="button"
                  role="tab"
                  id={`tab-${option.id}`}
                  aria-selected={tab === option.id}
                  aria-controls={`panel-${option.id}`}
                  onClick={() => setTab(option.id)}
                  className={[
                    'rounded-t-md border-b-2 px-3 py-2.5 text-sm font-medium transition-colors',
                    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring',
                    tab === option.id
                      ? 'tile-active border-transparent font-semibold text-text'
                      : 'border-transparent text-muted hover:text-text',
                  ].join(' ')}
                >
                  {option.label}
                </button>
              ))}
            </div>
            <div
              role="tabpanel"
              id={`panel-${tab}`}
              aria-labelledby={`tab-${tab}`}
              className="[&>*]:rounded-t-none"
            >
              {tab === 'queue' ? (
                <ApprovalQueueTable
                  items={items}
                  filter={filter}
                  onFilterChange={setFilter}
                  onSelect={handleSelect}
                />
              ) : (
                <PublishingHistoryTable
                  items={items}
                  filter={historyFilter}
                  onFilterChange={setHistoryFilter}
                  onSelect={handleSelect}
                />
              )}
            </div>
          </div>
        </>
      )}

      {selected ? <ResponseDrawer item={selected} onClose={handleClose} /> : null}
    </div>
  )
}
