import { CheckCircle2, ExternalLink, Loader2 } from 'lucide-react'
import { Link } from 'react-router'
import type { JobStatusResponse, ResponseUploadStatusResponse } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'

interface WorkflowProgressPanelProps {
  trackedStatus: ResponseUploadStatusResponse | undefined
  isTracking: boolean
  isStarting: boolean
  includesReplyStep: boolean
  isAgent3Completed: boolean
  analyzingJob: JobStatusResponse | undefined
  analyzedCount: number
  analyzingPercent: number
  responseJob: JobStatusResponse | undefined
  generatedCount: number
  responsePercent: number
}

/** Live two-step progress (review analysis, then AI replies) after an upload is started. */
export function WorkflowProgressPanel({
  trackedStatus,
  isTracking,
  isStarting,
  includesReplyStep,
  isAgent3Completed,
  analyzingJob,
  analyzedCount,
  analyzingPercent,
  responseJob,
  generatedCount,
  responsePercent,
}: WorkflowProgressPanelProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex w-full flex-1 flex-col items-center justify-center gap-4 rounded-lg border border-border bg-surface-muted/50 p-6 text-center text-xs"
    >
      <div className="flex flex-col items-center gap-2 text-center">
        {trackedStatus?.status === 'completed' ? (
          <Badge variant="success" className="shrink-0 px-2 py-0.5 text-[11px]">
            Completed
          </Badge>
        ) : (
          <Badge variant="info" className="shrink-0 px-2 py-0.5 text-[11px]">
            In progress
          </Badge>
        )}
        <div>
          <h2 className="text-sm font-semibold text-text">
            {trackedStatus?.status === 'completed'
              ? 'Processing complete'
              : 'Processing your reviews…'}
          </h2>
          <p className="mt-0.5 text-xs text-muted">
            {trackedStatus?.status === 'generating'
              ? 'Generating personalised AI replies…'
              : trackedStatus?.status === 'completed'
                ? 'Review analysis and AI replies are ready.'
                : 'Analysing sentiment, attributes, and preparing replies.'}
          </p>
        </div>
      </div>

      <ol className="flex w-full max-w-md flex-col items-center space-y-3">
        {/* Step 1: Review Analysis */}
        <li
          className={[
            'flex w-full flex-col items-center rounded-lg px-3 py-2.5 text-center',
            trackedStatus?.status !== 'generating' &&
            trackedStatus?.status !== 'completed'
              ? 'border border-brand/35 bg-brand/10'
              : 'border border-transparent',
          ].join(' ')}
        >
          <div className="flex flex-col items-center gap-1.5">
            {trackedStatus?.status === 'generating' ||
            trackedStatus?.status === 'completed' ? (
              <span
                aria-hidden="true"
                className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-success/40 bg-success/15 text-success"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
              </span>
            ) : (
              <span
                aria-hidden="true"
                className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-brand/40 bg-brand/15 text-brand"
              >
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              </span>
            )}
            <span className="font-medium text-text">1. Review Analysis</span>
            {isAgent3Completed && trackedStatus?.review_intelligence_job_id ? (
              <Link
                to={`/results/${encodeURIComponent(trackedStatus.review_intelligence_job_id)}`}
                className="inline-flex items-center gap-1 text-xs font-medium text-brand underline-offset-2 hover:underline"
              >
                View analysis
                <ExternalLink className="h-3 w-3" aria-hidden="true" />
              </Link>
            ) : null}
          </div>

          {trackedStatus?.status !== 'generating' &&
          trackedStatus?.status !== 'completed' ? (
            <div className="mt-2 flex w-full max-w-xs flex-col items-center space-y-1.5 text-center">
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface">
                <div
                  className="h-full bg-brand transition-all duration-300"
                  style={{ width: `${analyzingPercent}%` }}
                />
              </div>
              <span className="text-[11px] font-medium tabular-nums text-text">
                {analyzingPercent}%
              </span>
              <p className="text-[11px] text-muted">
                {isStarting && !isTracking
                  ? 'Starting analysis…'
                  : analyzingJob && analyzingJob.total > 0
                    ? `${analyzedCount} of ${analyzingJob.total} reviews analysed${
                        analyzingJob.failed > 0
                          ? ` (${analyzingJob.failed} failed)`
                          : ''
                      }`
                    : 'Analysing reviews…'}
              </p>
            </div>
          ) : null}
        </li>

        {/* Step 2: AI Reply Generation */}
        {includesReplyStep ? (
          <li
            className={[
              'flex w-full flex-col items-center rounded-lg px-3 py-2.5 text-center',
              trackedStatus?.status === 'generating'
                ? 'border border-brand/35 bg-brand/10'
                : 'border border-transparent',
            ].join(' ')}
          >
            <div className="flex flex-col items-center gap-1.5">
              {trackedStatus?.status === 'completed' ? (
                <span
                  aria-hidden="true"
                  className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-success/40 bg-success/15 text-success"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                </span>
              ) : trackedStatus?.status === 'generating' ? (
                <span
                  aria-hidden="true"
                  className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-brand/40 bg-brand/15 text-brand"
                >
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                </span>
              ) : (
                <span
                  aria-hidden="true"
                  className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-border bg-surface text-[11px] font-medium text-muted"
                >
                  2
                </span>
              )}
              <span
                className={[
                  'font-medium',
                  trackedStatus?.status === 'generating' ||
                  trackedStatus?.status === 'completed'
                    ? 'text-text'
                    : 'text-muted',
                ].join(' ')}
              >
                2. AI Reply Generation
              </span>
            </div>

            {trackedStatus?.status === 'generating' ? (
              <div className="mt-2 flex w-full max-w-xs flex-col items-center space-y-1.5 text-center">
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface">
                  <div
                    className="h-full bg-brand transition-all duration-300"
                    style={{ width: `${responsePercent}%` }}
                  />
                </div>
                <span className="text-[11px] font-medium tabular-nums text-text">
                  {responsePercent}%
                </span>
                <p className="text-[11px] text-muted">
                  {responseJob && responseJob.total > 0
                    ? `Generating replies: ${generatedCount} of ${responseJob.total}${
                        responseJob.failed > 0
                          ? ` (${responseJob.failed} failed)`
                          : ''
                      }`
                    : 'Generating personalised replies & checking brand voice…'}
                </p>
              </div>
            ) : null}
          </li>
        ) : null}
      </ol>

      {trackedStatus?.status === 'completed' ? (
        <p className="rounded-md border border-success/30 bg-success/10 px-3 py-1.5 text-center text-xs font-medium text-success">
          All done! Opening Replies & Approvals…
        </p>
      ) : null}
    </div>
  )
}
