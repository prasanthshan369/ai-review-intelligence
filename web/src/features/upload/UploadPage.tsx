import { useEffect, useState } from 'react'
import { ArrowRight, CheckCircle2, History, RotateCcw, X } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import { JobStatusCard } from '@/features/jobs/JobStatusCard'
import {
  clearLastAnalysisJobId,
  getLastAnalysisJobId,
  setLastAnalysisJobId,
} from '@/features/jobs/lastJobStorage'
import { loadDemoWorkbook } from '@/features/upload/demoSample'
import { HowItWorks } from '@/features/upload/HowItWorks'
import { UploadForm } from '@/features/upload/UploadForm'
import { useCreateExcelJob } from '@/features/upload/useCreateExcelJob'
import type { RowError } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'

function SkippedRowsTable({ rowErrors }: { rowErrors: RowError[] }) {
  return (
    <Card padding="sm" className="border-warning/30 bg-warning/10">
      <h2 className="text-sm font-semibold text-warning">
        Skipped rows ({rowErrors.length})
      </h2>
      <div className="mt-3 overflow-x-auto rounded-lg border border-border bg-surface">
        <table className="min-w-full divide-y divide-border text-left text-xs">
          <thead className="bg-surface-muted text-muted">
            <tr>
              <th className="px-3 py-2 font-medium">Row</th>
              <th className="px-3 py-2 font-medium">Review ID</th>
              <th className="px-3 py-2 font-medium">Reason</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border text-text">
            {rowErrors.map((rowErr) => (
              <tr key={`${rowErr.row_number}-${rowErr.review_id ?? ''}`}>
                <td className="px-3 py-2 font-mono">{rowErr.row_number}</td>
                <td className="px-3 py-2 font-mono">{rowErr.review_id ?? '—'}</td>
                <td className="px-3 py-2">{rowErr.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function RecentAnalysisBanner({
  jobId,
  onDismiss,
}: {
  jobId: string
  onDismiss: () => void
}) {
  return (
    <Card
      padding="sm"
      className="flex flex-col gap-3 border-brand/30 bg-surface sm:flex-row sm:items-center sm:justify-between"
      role="region"
      aria-label="Previous analysis"
    >
      <div className="flex items-start gap-3">
        <div className="rounded-lg bg-brand/10 p-2 text-brand">
          <History className="h-4 w-4" aria-hidden="true" />
        </div>
        <div>
          <p className="text-sm font-semibold text-text">Previous analysis available</p>
          <p className="mt-0.5 text-xs text-muted">
            Return to your recent results for job{' '}
            <code title={jobId} className="rounded bg-surface-muted px-1.5 py-0.5 font-mono text-text">
              {jobId.slice(0, 8)}
            </code>{' '}
            without re-uploading.
          </p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 sm:shrink-0">
        <Link
          to={`/results/${encodeURIComponent(jobId)}`}
          className="inline-flex items-center gap-2 rounded-lg bg-brand px-3.5 py-2 text-sm font-medium text-brand-foreground transition-colors hover:bg-brand-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
        >
          View previous results
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </Link>
        <Button
          variant="danger"
          size="sm"
          onClick={onDismiss}
          aria-label="Dismiss previous analysis"
          title="Dismiss"
        >
          <X className="h-4 w-4" aria-hidden="true" />
          <span className="sr-only sm:not-sr-only">Dismiss</span>
        </Button>
      </div>
    </Card>
  )
}

export function UploadPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const activeJobId = searchParams.get('job')?.trim() || null
  const [recentJobId, setRecentJobId] = useState<string | null>(() => getLastAnalysisJobId())
  const uploadMutation = useCreateExcelJob()
  const [isLoadingSample, setIsLoadingSample] = useState(false)
  const [sampleError, setSampleError] = useState<string | null>(null)

  useEffect(() => {
    if (activeJobId) {
      setLastAnalysisJobId(activeJobId)
    }
  }, [activeJobId])

  function handleSubmitFile(file: File, demo = false) {
    uploadMutation.mutate({ file, demo }, {
      onSuccess: (created) => {
        setLastAnalysisJobId(created.job_id)
        setRecentJobId(created.job_id)
        setSearchParams({ job: created.job_id })
      },
    })
  }

  async function handleTrySample() {
    setSampleError(null)
    setIsLoadingSample(true)
    try {
      handleSubmitFile(await loadDemoWorkbook(), true)
    } catch (err) {
      setSampleError(err instanceof Error ? err.message : 'Sample data could not be loaded')
    } finally {
      setIsLoadingSample(false)
    }
  }

  function handleUploadAnother() {
    uploadMutation.reset()
    setRecentJobId(getLastAnalysisJobId())
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      next.delete('job')
      return next
    })
  }

  function handleDismissRecent() {
    clearLastAnalysisJobId()
    setRecentJobId(null)
  }

  if (!activeJobId) {
    return (
      // Fill the viewport below the header on wide screens: upload card and the How it works
      // banner sit side by side and stretch, so no large blank area is left at the bottom.
      <div className="flex flex-col gap-6 lg:min-h-[calc(100vh-7.5rem)]">
        {recentJobId ? (
          <RecentAnalysisBanner jobId={recentJobId} onDismiss={handleDismissRecent} />
        ) : null}
        <div className="grid gap-6 lg:flex-1 lg:grid-cols-[3fr_2fr]">
          <UploadForm
            onSubmitFile={handleSubmitFile}
            isPending={uploadMutation.isPending}
            uploadPercent={uploadMutation.uploadPercent}
            error={uploadMutation.error}
            onClearError={uploadMutation.reset}
          />
          <HowItWorks
            onTrySample={handleTrySample}
            isTryingSample={isLoadingSample || uploadMutation.isPending}
            sampleError={sampleError}
          />
        </div>
      </div>
    )
  }

  const createdJob =
    uploadMutation.data?.job_id === activeJobId ? uploadMutation.data : undefined
  const skippedRows = createdJob?.row_errors ?? []

  return (
    <div className="flex flex-1 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {createdJob ? (
          <Badge variant="success" className="rounded-lg px-3 py-1.5 text-sm">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              Accepted {createdJob.accepted}{' '}
              {createdJob.accepted === 1 ? 'review' : 'reviews'}
            </span>
          </Badge>
        ) : (
          <div />
        )}
        <Button variant="secondary" onClick={handleUploadAnother}>
          <RotateCcw className="h-4 w-4" aria-hidden="true" />
          Upload another file
        </Button>
      </div>

      {skippedRows.length > 0 ? <SkippedRowsTable rowErrors={skippedRows} /> : null}

      <JobStatusCard jobId={activeJobId} />
    </div>
  )
}
