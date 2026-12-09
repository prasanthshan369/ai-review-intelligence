import { useCallback, useMemo, useRef, useState } from 'react'
import { CheckCircle2, Eye, X } from 'lucide-react'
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
import { Button } from '@/shared/ui/Button'
import { DemoDataBadge } from '@/shared/ui/DemoDataBadge'
import { ResponsesSkeleton } from '@/features/approvals/ResponsesSkeleton'
import { CenteredLoader } from '@/shared/ui/CenteredLoader'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { ExcelPreviewModal, type ExcelPreviewSheet } from '@/shared/ui/ExcelPreviewModal'
import { RetryableError } from '@/shared/ui/RetryableError'

function JobProgress({ jobId }: { jobId: string }) {
  const jobQuery = useResponseJob(jobId)
  if (jobQuery.isError) {
    return <ErrorMessage title="Unable to load reply job" error={jobQuery.error} />
  }
  const job = jobQuery.data
  if (!job || job.status === 'pending' || job.status === 'running') {
    return (
      <CenteredLoader
        label={`Generating replies${job ? ` for ${job.total} reviews` : ''}…`}
        hint="This may take a moment. Progress updates automatically."
      />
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
  const [searchParams, setSearchParams] = useSearchParams()
  const jobId = searchParams.get('job')?.trim() || null
  const alreadyResponded = searchParams.get('alreadyResponded') === '1'
  const [toastDismissed, setToastDismissed] = useState(false)
  const [tab, setTab] = useState<Tab>('queue')
  const [filter, setFilter] = useState<QueueFilter>('Pending')
  const [historyFilter, setHistoryFilter] = useState<HistoryFilter>('All')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [previewOpen, setPreviewOpen] = useState(false)
  const returnFocusRef = useRef<HTMLElement | null>(null)

  const jobQuery = useResponseJob(jobId)
  const jobReady = !jobId || jobQuery.data?.status === 'completed'
  const responsesQuery = useResponses(jobId, jobReady)
  const items = useMemo(() => responsesQuery.data ?? [], [responsesQuery.data])
  const counts = useMemo(() => computeResponseCounts(items), [items])
  const selected = items.find((item) => item.id === selectedId) ?? null

  const previewSheets = useMemo<ExcelPreviewSheet[]>(() => {
    if (items.length === 0) {
      return []
    }
    const responseRows = items.map((item) => [
      item.review_id,
      item.business_name,
      item.review_sentiment,
      item.reply?.generated_response ?? item.error_details ?? '—',
      item.guardrail_status,
      item.approval_status,
      item.publishing_status,
    ])
    const noteRows = items.map((item) => [
      item.review_id,
      item.attempts,
      item.uniqueness?.uniqueness_score !== null && item.uniqueness?.uniqueness_score !== undefined
        ? item.uniqueness.uniqueness_score.toFixed(2)
        : null,
      item.reply?.contextual_relevance !== null && item.reply?.contextual_relevance !== undefined
        ? item.reply.contextual_relevance.toFixed(2)
        : null,
      item.uniqueness?.max_similarity !== null && item.uniqueness?.max_similarity !== undefined
        ? item.uniqueness.max_similarity.toFixed(2)
        : null,
      item.approval_required,
      (item.manual_review_reasons ?? []).join('; '),
      item.auto_approved,
    ])
    return [
      {
        name: 'Review Responses',
        columns: [
          'Review ID',
          'Business Name',
          'Sentiment',
          'Generated Reply',
          'Guardrail',
          'Approval Status',
          'Publishing Status',
        ],
        rows: responseRows,
      },
      {
        name: 'Review Notes',
        columns: [
          'Review ID',
          'Attempts',
          'Uniqueness',
          'Contextual Relevance',
          'Max Similarity',
          'Approval Required',
          'Manual Review Reasons',
          'Auto Approved',
        ],
        rows: noteRows,
      },
    ]
  }, [items])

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
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="page-title text-xl font-semibold tracking-tight text-text">
            Review Response Intelligence Agent
          </h1>
          <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted">
            {jobId ? (
              <>
                Reply job{' '}
                <code title={jobId} className="rounded bg-brand/10 px-1.5 py-0.5 font-mono text-text">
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
            {jobQuery.data?.is_demo ? <DemoDataBadge /> : null}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {jobReady && items.length > 0 ? (
            <Button variant="secondary" onClick={() => setPreviewOpen(true)}>
              <Eye className="h-4 w-4" aria-hidden="true" />
              Preview Excel
            </Button>
          ) : null}
          {jobId && jobReady ? <ResponseExcelButton jobId={jobId} /> : null}
        </div>
      </div>

      {alreadyResponded && !toastDismissed ? (
        <div
          role="status"
          className="fixed bottom-8 left-6 right-6 z-50 flex items-center gap-3 overflow-hidden rounded-xl border border-border bg-bg py-3.5 pl-5 pr-6 text-sm text-text shadow-xl sm:bottom-12 sm:left-auto sm:right-12 sm:max-w-md"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0 text-success" aria-hidden="true" />
          <p className="font-medium text-text">
            All reviews already have AI responses. You can view them in AI Responses.
          </p>
          <button
            type="button"
            onClick={() => {
              setToastDismissed(true)
              const next = new URLSearchParams(searchParams)
              next.delete('alreadyResponded')
              setSearchParams(next, { replace: true })
            }}
            aria-label="Dismiss notification"
            className="ml-1 rounded-md p-1 text-danger transition-colors hover:bg-danger/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
          <span aria-hidden="true" className="absolute inset-y-0 right-0 w-1.5 bg-text" />
        </div>
      ) : null}

      {jobId ? <JobProgress jobId={jobId} /> : null}

      {!jobReady ? null : responsesQuery.isPending ? (
        <ResponsesSkeleton />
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

      {selected ? (
        <ResponseDrawer
          item={selected}
          onClose={handleClose}
          onItemReplaced={(updated) => setSelectedId(updated.id)}
        />
      ) : null}

      <ExcelPreviewModal
        open={previewOpen}
        onClose={() => setPreviewOpen(false)}
        title="Responses Excel Preview"
        sheets={previewSheets}
      />
    </div>
  )
}
