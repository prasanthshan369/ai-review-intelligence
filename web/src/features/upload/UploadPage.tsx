import { CheckCircle2, RotateCcw } from 'lucide-react'
import { useSearchParams } from 'react-router'
import { JobStatusCard } from '@/features/jobs/JobStatusCard'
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

export function UploadPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const activeJobId = searchParams.get('job')?.trim() || null
  const uploadMutation = useCreateExcelJob()

  function handleSubmitFile(file: File) {
    uploadMutation.mutate(file, {
      onSuccess: (created) => {
        setSearchParams({ job: created.job_id })
      },
    })
  }

  function handleUploadAnother() {
    uploadMutation.reset()
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      next.delete('job')
      return next
    })
  }

  if (!activeJobId) {
    return (
      <div className="space-y-6">
        <UploadForm
          onSubmitFile={handleSubmitFile}
          isPending={uploadMutation.isPending}
          uploadPercent={uploadMutation.uploadPercent}
          error={uploadMutation.error}
          onClearError={uploadMutation.reset}
        />
        <HowItWorks />
      </div>
    )
  }

  const createdJob =
    uploadMutation.data?.job_id === activeJobId ? uploadMutation.data : undefined
  const skippedRows = createdJob?.row_errors ?? []

  return (
    <div className="space-y-4">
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
