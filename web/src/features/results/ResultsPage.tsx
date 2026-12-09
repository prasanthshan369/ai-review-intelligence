import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeft, CheckCircle2, Eye, MessageSquareReply, Upload, X } from 'lucide-react'
import { Link, useLocation, useParams } from 'react-router'
import { JobStatusCard } from '@/features/jobs/JobStatusCard'
import {
  clearLastAnalysisJobId,
  getLastAnalysisJobId,
  setLastAnalysisJobId,
} from '@/features/jobs/lastJobStorage'
import { useJobStatus } from '@/features/jobs/useJobStatus'
import { AttributeBars } from '@/features/results/AttributeBars'
import { GenerateRepliesButton } from '@/features/approvals/GenerateRepliesButton'
import { ResultsSkeleton } from '@/features/results/ResultsSkeleton'
import { DownloadExcelButton } from '@/features/results/DownloadExcelButton'
import { EvidenceDrawer } from '@/features/results/EvidenceDrawer'
import { RecurringLists } from '@/features/results/RecurringLists'
import { ReviewTable } from '@/features/results/ReviewTable'
import { buildReviewRows, type ReviewRow } from '@/features/results/selectors'
import { SentimentDonut } from '@/features/results/SentimentDonut'
import { SummaryCards } from '@/features/results/SummaryCards'
import { useJobResults } from '@/features/results/useJobResults'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { DemoDataBadge } from '@/shared/ui/DemoDataBadge'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { ExcelPreviewModal, type ExcelPreviewSheet } from '@/shared/ui/ExcelPreviewModal'
import { RetryableError } from '@/shared/ui/RetryableError'

export function ResultsPage() {
  const { jobId } = useParams<{ jobId: string }>()
  const location = useLocation()
  const isSampleReadyNav = Boolean(
    (location.state as { sampleReady?: boolean } | null)?.sampleReady,
  )
  const [showSampleReadyBanner, setShowSampleReadyBanner] = useState(isSampleReadyNav)
  const [selectedBusiness, setSelectedBusiness] = useState('')
  const [selectedReviewId, setSelectedReviewId] = useState<string | null>(null)
  const [previewOpen, setPreviewOpen] = useState(false)
  const returnFocusRef = useRef<HTMLElement | null>(null)

  const statusQuery = useJobStatus(jobId ?? null)
  const isUnavailableJob = statusQuery.isError && statusQuery.error.status === 404

  useEffect(() => {
    if (jobId && statusQuery.isSuccess) {
      setLastAnalysisJobId(jobId)
    }
  }, [jobId, statusQuery.isSuccess])

  useEffect(() => {
    if (jobId && isUnavailableJob && getLastAnalysisJobId() === jobId) {
      clearLastAnalysisJobId()
    }
  }, [isUnavailableJob, jobId])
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

  const previewSheets = useMemo<ExcelPreviewSheet[]>(() => {
    if (!resultsQuery.data) {
      return []
    }
    const summaryRows = reviewRows.map((row) => [
      row.review_id,
      row.business_name,
      row.star_rating,
      row.sentiment ?? row.error ?? 'Failed',
      row.confidence !== null ? Math.round(row.confidence * 100) : null,
      row.result.analysis?.complaint_categories.join(', ') ?? '',
      row.status,
    ])
    const attributeRows = reviewRows.flatMap((row) =>
      (row.result.attributes ?? []).map((attr) => [
        row.review_id,
        row.business_name,
        attr.attribute,
        attr.attribute_category,
        attr.sentiment,
        Math.round(attr.confidence * 100),
        attr.evidence,
      ]),
    )
    return [
      {
        name: 'Review Summary',
        columns: [
          'Review ID',
          'Business Name',
          'Stars',
          'Overall Sentiment',
          'Confidence %',
          'Complaint Categories',
          'Status',
        ],
        rows: summaryRows,
      },
      {
        name: 'Attribute Sentiment',
        columns: [
          'Review ID',
          'Business Name',
          'Attribute',
          'Category',
          'Sentiment',
          'Confidence %',
          'Evidence',
        ],
        rows: attributeRows,
      },
    ]
  }, [resultsQuery.data, reviewRows])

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
          <h1 className="page-title text-xl font-semibold tracking-tight text-text">
            Analysis Results
          </h1>
          <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted">
            <span>
              Review Sentiment &amp; Attribute Intelligence Agent · Job{' '}
              <code
                title={jobId}
                className="rounded bg-brand/10 px-1.5 py-0.5 font-mono text-text"
              >
                {shortJobId}
              </code>
            </span>
            {statusQuery.data?.is_demo ? <DemoDataBadge /> : null}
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
          {jobId && isCompleted && resultsQuery.data ? (
            <Button variant="secondary" onClick={() => setPreviewOpen(true)}>
              <Eye className="h-4 w-4" aria-hidden="true" />
              Preview Excel
            </Button>
          ) : null}
          {jobId && isCompleted ? <DownloadExcelButton jobId={jobId} /> : null}
        </div>
      </div>

      {showSampleReadyBanner && isCompleted ? (
        <div
          role="status"
          className="flex items-center justify-between gap-3 rounded-xl border border-success/30 bg-success/10 px-4 py-3 text-sm text-text"
        >
          <div className="flex items-center gap-2.5">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-success" aria-hidden="true" />
            <span>
              Sample data ready — showing simulated AI analysis for the demo reviews.
            </span>
          </div>
          <button
            type="button"
            onClick={() => setShowSampleReadyBanner(false)}
            aria-label="Dismiss sample data notice"
            className="rounded-md p-1 text-muted transition-colors hover:bg-surface hover:text-text"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      ) : null}

      {jobId && isCompleted ? (
        <Card
          padding="sm"
          className="flex flex-col gap-4 border-brand/30 bg-brand/5 sm:flex-row sm:items-center sm:justify-between"
          role="region"
          aria-label="Next step"
        >
          <div className="flex items-start gap-3">
            <div className="rounded-lg bg-brand/15 p-2 text-brand">
              <MessageSquareReply className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <span className="text-xs font-semibold uppercase tracking-wide text-brand">
                Next step
              </span>
              <h2 className="mt-0.5 text-base font-semibold text-text">
                Generate personalized AI replies
              </h2>
              <p className="mt-0.5 text-sm text-muted">
                Create unique, guardrail-checked responses for your analyzed reviews and send them to the approval queue.
              </p>
            </div>
          </div>
          <GenerateRepliesButton
            reviewIntelligenceJobId={jobId}
            className="w-full sm:w-auto sm:shrink-0"
            buttonClassName="w-full px-5 py-2.5 text-sm font-semibold shadow-sm sm:w-auto"
          />
        </Card>
      ) : null}

      {!jobId ? (
        <ErrorMessage error={{ message: 'Missing job ID' }} title="Unable to load results" />
      ) : statusQuery.isPending ? (
        <ResultsSkeleton />
      ) : isUnavailableJob ? (
        <Card className="mx-auto flex max-w-2xl flex-col items-center gap-4 text-center">
          <div className="space-y-1">
            <h2 className="text-lg font-semibold text-text">
              Analysis job unavailable or expired
            </h2>
            <p className="text-sm text-muted">
              This analysis job could not be found. It may have expired or been removed. Upload a
              workbook to run a new analysis.
            </p>
          </div>
          <Link
            to="/"
            className="inline-flex items-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-brand-foreground transition-colors hover:bg-brand-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
          >
            <Upload className="h-4 w-4" aria-hidden="true" />
            Upload &amp; Analyse
          </Link>
        </Card>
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
            <div className="lg:col-span-5 lg:h-full">
              <SentimentDonut results={resultsQuery.data.results} />
            </div>
            <div className="lg:col-span-7 lg:h-full">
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

      <ExcelPreviewModal
        open={previewOpen}
        onClose={() => setPreviewOpen(false)}
        title="Analysis Excel Preview"
        sheets={previewSheets}
      />
    </div>
  )
}
