import { useCallback, useMemo, useRef, useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { Link, useParams } from 'react-router'
import { JobStatusCard } from '@/features/jobs/JobStatusCard'
import { useJobStatus } from '@/features/jobs/useJobStatus'
import { AttributeBars } from '@/features/results/AttributeBars'
import { GenerateRepliesButton } from '@/features/approvals/GenerateRepliesButton'
import { DownloadExcelButton } from '@/features/results/DownloadExcelButton'
import { EvidenceDrawer } from '@/features/results/EvidenceDrawer'
import { RecurringLists } from '@/features/results/RecurringLists'
import { ReviewTable } from '@/features/results/ReviewTable'
import { buildReviewRows, type ReviewRow } from '@/features/results/selectors'
import { SentimentDonut } from '@/features/results/SentimentDonut'
import { SummaryCards } from '@/features/results/SummaryCards'
import { useJobResults } from '@/features/results/useJobResults'
import { Card } from '@/shared/ui/Card'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { RetryableError } from '@/shared/ui/RetryableError'

function ResultsSkeleton() {
  return (
    <div className="space-y-6" aria-label="Loading analysis results">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {Array.from({ length: 5 }).map((_, idx) => (
          <Card key={idx} padding="sm" className="animate-pulse space-y-3">
            <div className="h-3 w-24 rounded bg-surface-muted" />
            <div className="h-7 w-16 rounded bg-surface-muted" />
          </Card>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="h-80 animate-pulse space-y-4 lg:col-span-5">
          <div className="h-4 w-36 rounded bg-surface-muted" />
          <div className="mx-auto h-44 w-44 rounded-full bg-surface-muted" />
        </Card>
        <Card className="h-80 animate-pulse space-y-4 lg:col-span-7">
          <div className="h-4 w-48 rounded bg-surface-muted" />
          <div className="space-y-3 pt-4">
            <div className="h-5 w-4/5 rounded bg-surface-muted" />
            <div className="h-5 w-3/4 rounded bg-surface-muted" />
            <div className="h-5 w-2/3 rounded bg-surface-muted" />
            <div className="h-5 w-1/2 rounded bg-surface-muted" />
          </div>
        </Card>
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="h-44 animate-pulse space-y-3">
          <div className="h-4 w-36 rounded bg-surface-muted" />
          <div className="h-10 w-full rounded bg-surface-muted" />
        </Card>
        <Card className="h-44 animate-pulse space-y-3">
          <div className="h-4 w-36 rounded bg-surface-muted" />
          <div className="h-10 w-full rounded bg-surface-muted" />
        </Card>
      </div>
    </div>
  )
}

export function ResultsPage() {
  const { jobId } = useParams<{ jobId: string }>()
  const [selectedBusiness, setSelectedBusiness] = useState('')
  const [selectedReviewId, setSelectedReviewId] = useState<string | null>(null)
  const returnFocusRef = useRef<HTMLElement | null>(null)

  const statusQuery = useJobStatus(jobId ?? null)
  const isCompleted = statusQuery.data?.status === 'completed'
  const resultsQuery = useJobResults(jobId, isCompleted)

  const reviewRows = useMemo(
    () =>
      resultsQuery.data
        ? buildReviewRows(resultsQuery.data.results, resultsQuery.data.reviews)
        : [],
    [resultsQuery.data],
  )

  const selectedRow = useMemo(
    () => reviewRows.find((row) => row.review_id === selectedReviewId) ?? null,
    [reviewRows, selectedReviewId],
  )

  const handleSelectRow = useCallback((row: ReviewRow, triggerEl: HTMLElement) => {
    returnFocusRef.current = triggerEl
    setSelectedReviewId(row.review_id)
  }, [])

  const handleCloseDrawer = useCallback(() => {
    setSelectedReviewId(null)
    window.requestAnimationFrame(() => {
      returnFocusRef.current?.focus()
    })
  }, [])

  const shortJobId = jobId ? jobId.slice(0, 8) : 'unknown'

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-text">
            Analysis Results
          </h1>
          <p className="mt-0.5 text-xs text-muted">
            Review Sentiment &amp; Attribute Intelligence Agent · Job{' '}
            <code
              title={jobId}
              className="rounded bg-surface-muted px-1.5 py-0.5 font-mono text-text"
            >
              {shortJobId}
            </code>
          </p>
        </div>

        <div className="flex flex-wrap items-start gap-2">
          <Link
            to="/"
            className="inline-flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-sm font-medium text-text transition-colors hover:bg-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Back to upload
          </Link>
          {jobId && isCompleted ? <DownloadExcelButton jobId={jobId} /> : null}
          {/* The next step after analysis, so it is the primary action. */}
          {jobId && isCompleted ? <GenerateRepliesButton reviewIntelligenceJobId={jobId} /> : null}
        </div>
      </div>

      {!jobId ? (
        <ErrorMessage error={{ message: 'Missing job ID' }} title="Unable to load results" />
      ) : statusQuery.isPending ? (
        <ResultsSkeleton />
      ) : statusQuery.isError || !isCompleted ? (
        <JobStatusCard jobId={jobId} />
      ) : resultsQuery.isPending ? (
        <ResultsSkeleton />
      ) : resultsQuery.isError ? (
        <RetryableError
          error={resultsQuery.error}
          title="Unable to load results"
          onRetry={() => {
            void resultsQuery.refetch()
          }}
          isRetrying={resultsQuery.isFetching}
        />
      ) : (
        <div className="space-y-6">
          <SummaryCards batch={resultsQuery.data} />
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="lg:col-span-5">
              <SentimentDonut results={resultsQuery.data.results} />
            </div>
            <div className="lg:col-span-7">
              <AttributeBars
                attributeImportance={resultsQuery.data.attribute_importance}
                selectedBusiness={selectedBusiness}
                onSelectBusiness={setSelectedBusiness}
              />
            </div>
          </div>
          <RecurringLists
            recurringNegative={resultsQuery.data.recurring_negative ?? []}
            recurringPositive={resultsQuery.data.recurring_positive ?? []}
            selectedBusiness={selectedBusiness}
          />
          <ReviewTable
            rows={reviewRows}
            selectedBusiness={selectedBusiness}
            onSelectRow={handleSelectRow}
          />
        </div>
      )}

      {selectedRow ? (
        <EvidenceDrawer
          key={selectedRow.review_id}
          row={selectedRow}
          notMentioned={resultsQuery.data?.not_mentioned_attributes?.[selectedRow.review_id] ?? []}
          onClose={handleCloseDrawer}
        />
      ) : null}
    </div>
  )
}
