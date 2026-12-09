import { useEffect, useRef, useState } from 'react'
import { ArrowRight, History, RotateCcw, X } from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { formatCreatedAt } from '@/features/jobs/formatJobTime'
import { JobStatusCard } from '@/features/jobs/JobStatusCard'
import {
  clearLastAnalysisJobId,
  getLastAnalysisJobId,
  setLastAnalysisJobId,
} from '@/features/jobs/lastJobStorage'
import { useJobStatus } from '@/features/jobs/useJobStatus'
import { getActiveUpload } from '@/features/upload/activeUploadStorage'
import { runDemoSample } from '@/features/upload/demoSample'
import { HowItWorks } from '@/features/upload/HowItWorks'
import { UnifiedUploadCard } from '@/features/upload/UnifiedUploadCard'
import type { RowError } from '@/shared/api/types'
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

function formatInputFilename(raw: string | null | undefined): string | null {
  if (!raw) {
    return null
  }
  const trimmed = raw.trim()
  if (!trimmed) {
    return null
  }
  if (trimmed.startsWith('demo-sample:')) {
    return trimmed.slice('demo-sample:'.length)
  }
  if (trimmed.startsWith('agent3-import:')) {
    return trimmed.slice('agent3-import:'.length)
  }
  return trimmed
}

function RecentAnalysisBanner({
  jobId,
  onDismiss,
}: {
  jobId: string
  onDismiss: () => void
}) {
  const { data: job, isError, error } = useJobStatus(jobId)

  useEffect(() => {
    if (isError && error.status === 404) {
      onDismiss()
    }
  }, [error, isError, onDismiss])

  if (job && job.status !== 'completed') {
    return null
  }

  const filename = formatInputFilename(job?.input_filename)
  const analysedAt = job ? formatCreatedAt(job.finished_at ?? job.created_at) : null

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
            {filename ? (
              <>
                <span className="font-medium text-text">{filename}</span>
                {analysedAt ? ` · Analysed ${analysedAt}` : ''}
              </>
            ) : (
              'Return to your most recent completed analysis without re-uploading.'
            )}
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
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const activeJobId = searchParams.get('job')?.trim() || null
  const [recentJobId, setRecentJobId] = useState<string | null>(() => getLastAnalysisJobId())
  const [isAutoReplyActive, setIsAutoReplyActive] = useState<boolean>(() =>
    Boolean(getActiveUpload()),
  )
  const [isUploadBusy, setIsUploadBusy] = useState(false)
  const [isLoadingSample, setIsLoadingSample] = useState(false)
  const [sampleError, setSampleError] = useState<string | null>(null)
  const isTrySampleRunningRef = useRef(false)
  const demoAbortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => {
      demoAbortRef.current?.abort()
    }
  }, [])

  useEffect(() => {
    if (activeJobId) {
      setLastAnalysisJobId(activeJobId)
    }
  }, [activeJobId])

  function handleJobStarted(jobId: string) {
    setLastAnalysisJobId(jobId)
    setRecentJobId(jobId)
  }

  async function handleTrySample() {
    if (isTrySampleRunningRef.current || isUploadBusy) {
      return
    }
    isTrySampleRunningRef.current = true
    const controller = new AbortController()
    demoAbortRef.current = controller
    setSampleError(null)
    setIsLoadingSample(true)
    try {
      const jobId = await runDemoSample(controller.signal)
      if (controller.signal.aborted) {
        return
      }
      handleJobStarted(jobId)
      void navigate(`/results/${encodeURIComponent(jobId)}`, {
        state: { sampleReady: true },
      })
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        return
      }
      setSampleError(err instanceof Error ? err.message : 'Sample data could not be loaded')
    } finally {
      isTrySampleRunningRef.current = false
      if (demoAbortRef.current === controller) {
        demoAbortRef.current = null
      }
      if (!controller.signal.aborted) {
        setIsLoadingSample(false)
      }
    }
  }

  function handleUploadAnother() {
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
        {recentJobId && !isAutoReplyActive ? (
          <RecentAnalysisBanner jobId={recentJobId} onDismiss={handleDismissRecent} />
        ) : null}
        <div className="grid gap-6 lg:flex-1 lg:grid-cols-[3fr_2fr]">
          <UnifiedUploadCard
            onJobStarted={handleJobStarted}
            onActiveUploadChange={setIsAutoReplyActive}
            onBusyChange={setIsUploadBusy}
          />
          <HowItWorks
            onTrySample={handleTrySample}
            isTryingSample={isLoadingSample}
            disabled={isUploadBusy}
            sampleError={sampleError}
          />
        </div>
      </div>
    )
  }

  const skippedRows: RowError[] = []

  return (
    <div className="flex flex-1 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div />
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
