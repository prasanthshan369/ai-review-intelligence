import { useEffect, useState } from 'react'
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  Loader2,
  XCircle,
  type LucideIcon,
} from 'lucide-react'
import { Link } from 'react-router'
import { formatCreatedAt, formatElapsed } from '@/features/jobs/formatJobTime'
import { useJobStatus } from '@/features/jobs/useJobStatus'
import type { JobStatus } from '@/shared/api/types'
import { Badge, type BadgeVariant } from '@/shared/ui/Badge'
import { Card } from '@/shared/ui/Card'
import { CenteredLoader } from '@/shared/ui/CenteredLoader'
import { Skeleton, SkeletonRegion } from '@/shared/ui/Skeleton'
import { RetryableError } from '@/shared/ui/RetryableError'

interface JobStatusCardProps {
  jobId: string
}

const STATUS_CONFIG: Record<
  JobStatus,
  { label: string; variant: BadgeVariant; Icon: LucideIcon; spin?: boolean }
> = {
  pending: {
    label: 'Pending',
    variant: 'warning',
    Icon: Clock,
  },
  running: {
    label: 'Running',
    variant: 'info',
    Icon: Loader2,
    spin: true,
  },
  completed: {
    label: 'Completed',
    variant: 'success',
    Icon: CheckCircle2,
  },
  failed: {
    label: 'Failed',
    variant: 'danger',
    Icon: XCircle,
  },
}

export function JobStatusCard({ jobId }: JobStatusCardProps) {
  const { data: job, error, isError, isPending, isFetching, refetch } = useJobStatus(jobId)
  const isActive = job?.status === 'pending' || job?.status === 'running'
  const [nowMs, setNowMs] = useState(() => Date.now())

  useEffect(() => {
    if (!isActive) {
      return
    }
    const timerId = window.setInterval(() => {
      setNowMs(Date.now())
    }, 1_000)
    return () => window.clearInterval(timerId)
  }, [isActive])

  if (isPending) {
    return (
      <SkeletonRegion
        label="Loading job status"
        className="mx-auto w-full max-w-xl space-y-4 rounded-xl border border-border bg-surface p-6"
      >
        <Skeleton className="h-5 w-40" />
        <Skeleton className="h-3 w-64" />
        <Skeleton className="h-2 w-full rounded-full" />
        <div className="flex gap-3">
          <Skeleton className="h-8 w-24" />
          <Skeleton className="h-8 w-24" />
        </div>
      </SkeletonRegion>
    )
  }

  if (isError) {
    return (
      <RetryableError
        error={error}
        title="Unable to load job"
        onRetry={() => {
          void refetch()
        }}
        isRetrying={isFetching}
      />
    )
  }

  const { label, variant, Icon, spin } = STATUS_CONFIG[job.status]
  const reviewWord = job.total === 1 ? 'review' : 'reviews'

  return (
    <Card className="flex flex-1 flex-col">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-text">Analysis Job</h1>
          <p className="mt-1 font-mono text-xs text-muted">{job.job_id}</p>
        </div>
        <Badge variant={variant}>
          <Icon className={`h-3.5 w-3.5 ${spin ? 'animate-spin' : ''}`} aria-hidden="true" />
          {label}
        </Badge>
      </div>

      <dl className="mt-5 grid grid-cols-1 gap-4 border-t border-border pt-4 text-sm sm:grid-cols-3">
        <div>
          <dt className="text-xs font-medium text-muted">File total</dt>
          <dd className="mt-0.5 font-semibold text-text">
            {job.total} {reviewWord}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-muted">Created</dt>
          <dd className="mt-0.5 text-text">{formatCreatedAt(job.created_at)}</dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-muted">Elapsed</dt>
          <dd className="mt-0.5 font-mono text-text">
            {formatElapsed(job.created_at, job.finished_at, nowMs)}
          </dd>
        </div>
      </dl>

      {job.status === 'pending' ? (
        <div className="mt-6 flex flex-1 flex-col">
          <CenteredLoader
            contained
            className="flex-1"
            icon={<Clock className="h-5 w-5" aria-hidden="true" />}
            iconClassName="bg-warning/15 text-warning"
            label={`Job queued for ${job.total} ${reviewWord}…`}
            hint="Waiting to start. Progress updates automatically."
          />
        </div>
      ) : null}

      {job.status === 'running' ? (
        <div className="mt-6 flex flex-1 flex-col">
          <CenteredLoader
            contained
            className="flex-1"
            icon={<Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />}
            iconClassName="bg-info/15 text-info"
            label={`Analyzing ${job.total} ${reviewWord}…`}
            hint="Extracting sentiment, attributes, and evidence. Progress updates automatically."
          />
        </div>
      ) : null}

      {job.status === 'completed' ? (
        <div className="mt-5 flex flex-1 flex-col gap-4">
          <div className="grid grid-cols-3 gap-3 rounded-lg border border-success/30 bg-success/10 p-4 text-sm">
            <div>
              <div className="text-xs font-medium text-success">Total</div>
              <div className="mt-0.5 text-lg font-semibold text-text">{job.total}</div>
            </div>
            <div>
              <div className="text-xs font-medium text-success">Succeeded</div>
              <div className="mt-0.5 text-lg font-semibold text-text">{job.succeeded}</div>
            </div>
            <div>
              <div className="text-xs font-medium text-success">Failed</div>
              <div className="mt-0.5 text-lg font-semibold text-text">{job.failed}</div>
            </div>
          </div>
          <div className="mt-auto flex justify-end">
            <Link
              to={`/results/${encodeURIComponent(job.job_id)}`}
              className="inline-flex items-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-brand-foreground transition-colors hover:bg-brand-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
            >
              View results
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </div>
      ) : null}

      {job.status === 'failed' ? (
        <div
          role="alert"
          className="mt-5 rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger"
        >
          <span className="font-medium">Job failed:</span>{' '}
          {job.error || 'Processing failed without additional details.'}
        </div>
      ) : null}
    </Card>
  )
}
