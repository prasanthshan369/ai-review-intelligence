import { AlertTriangle, BarChart3, CheckCircle2, Loader2, MessageSquareReply } from 'lucide-react'
import type { ResponseUploadCreated } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'

interface UploadInspectionSummaryProps {
  inspected: ResponseUploadCreated
  isTracking: boolean
  isStarting: boolean
  onStart: (mode: 'view' | 'replies') => void
  onChooseAnotherFile: () => void
}

/** What the server found in an uploaded workbook: format, counts, dedup summary and issues. */
export function UploadInspectionSummary({
  inspected,
  isTracking,
  isStarting,
  onStart,
  onChooseAnotherFile,
}: UploadInspectionSummaryProps) {
  const warnings = inspected.warnings ?? []
  const rowErrors = inspected.row_errors ?? []

  return (
    <>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-success">
        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        Workbook uploaded and validated successfully · Format detected
      </span>
      <Badge variant={inspected.detected_kind === 'agent3_export' ? 'success' : 'info'}>
        {inspected.detected_kind === 'agent3_export'
          ? 'Analysis Export Detected'
          : 'Raw Review Excel Detected'}
      </Badge>
    </div>

    <div className="grid grid-cols-3 gap-2">
      <div className="flex items-center justify-between rounded-md border border-border bg-surface-muted px-2.5 py-1.5 text-xs">
        <span className="text-muted">Total</span>
        <strong className="font-semibold text-text">{inspected.review_count}</strong>
      </div>
      <div className="flex items-center justify-between rounded-md border border-border bg-surface-muted px-2.5 py-1.5 text-xs">
        <span className="text-muted">Valid</span>
        <strong className="font-semibold text-success">{inspected.valid_count}</strong>
      </div>
      <div className="flex items-center justify-between rounded-md border border-border bg-surface-muted px-2.5 py-1.5 text-xs">
        <span className="text-muted">Invalid</span>
        <strong
          className={
            rowErrors.length > 0
              ? 'font-semibold text-warning'
              : 'font-semibold text-text'
          }
        >
          {rowErrors.length}
        </strong>
      </div>
    </div>

    {inspected.summary ? (
      <div
        aria-label="Upload deduplication summary"
        className="grid grid-cols-2 gap-2 sm:grid-cols-4"
      >
        <div className="flex items-center justify-between rounded-md border border-border bg-surface px-2.5 py-1.5 text-xs">
          <span className="text-muted">New</span>
          <strong className="font-semibold text-brand">
            {inspected.summary.new_reviews}
          </strong>
        </div>
        <div className="flex items-center justify-between rounded-md border border-border bg-surface px-2.5 py-1.5 text-xs">
          <span className="text-muted">Updated</span>
          <strong className="font-semibold text-text">
            {inspected.summary.updated_reviews}
          </strong>
        </div>
        <div className="flex items-center justify-between rounded-md border border-border bg-surface px-2.5 py-1.5 text-xs">
          <span className="text-muted">Skipped</span>
          <strong className="font-semibold text-success">
            {inspected.summary.already_processed}
          </strong>
        </div>
        <div className="flex items-center justify-between rounded-md border border-border bg-surface px-2.5 py-1.5 text-xs">
          <span className="text-muted">To analyze</span>
          <strong className="font-semibold text-text">
            {inspected.summary.reviews_sent_to_gemini}
          </strong>
        </div>
      </div>
    ) : null}

    {warnings.length > 0 ? (
      <div className="space-y-1 rounded-md border border-warning/30 bg-warning/10 p-2.5 text-xs text-text">
        {warnings.map((warning) => (
          <p key={warning} className="flex items-center gap-1.5">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
            <span>{warning}</span>
          </p>
        ))}
      </div>
    ) : null}

    {rowErrors.length > 0 ? (
      <div className="space-y-1 rounded-md border border-warning/30 bg-warning/10 p-2.5 text-xs text-text">
        <p className="font-semibold text-warning">
          Row validation issues ({rowErrors.length})
        </p>
        <ul className="max-h-24 space-y-0.5 overflow-y-auto text-muted">
          {rowErrors.map((err) => (
            <li key={`${err.row_number}-${err.review_id ?? ''}`}>
              Row {err.row_number} ({err.review_id ?? '—'}): {err.reason}
            </li>
          ))}
        </ul>
      </div>
    ) : null}

    {!isTracking && inspected.detected_kind === 'agent3_export' ? (
      <div className="space-y-2 border-t border-border pt-3">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <Button
            type="button"
            variant="secondary"
            className="w-full"
            onClick={() => onStart('view')}
            disabled={isStarting}
          >
            {isStarting ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <BarChart3 className="h-4 w-4" aria-hidden="true" />
            )}
            View Analysis
          </Button>
          <Button
            type="button"
            variant="primary"
            className="w-full"
            onClick={() => onStart('replies')}
            disabled={isStarting}
          >
            {isStarting ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <MessageSquareReply className="h-4 w-4" aria-hidden="true" />
            )}
            Generate Replies
          </Button>
        </div>
        <button
          type="button"
          onClick={onChooseAnotherFile}
          disabled={isStarting}
          className="w-full py-1 text-center text-xs font-medium text-muted transition-colors hover:text-text disabled:cursor-not-allowed disabled:opacity-50"
        >
          Choose another file
        </button>
      </div>
    ) : null}
    </>
  )
}
