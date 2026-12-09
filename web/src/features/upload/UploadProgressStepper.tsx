import { Check, Loader2, X } from 'lucide-react'
import { Badge } from '@/shared/ui/Badge'

export type UploadStepState = 'pending' | 'active' | 'completed' | 'failed'

export interface UploadStepperStatuses {
  upload: UploadStepState
  detect: UploadStepState
  validate: UploadStepState
}

interface UploadProgressStepperProps {
  statuses: UploadStepperStatuses
  uploadPercent: number | null
  isSuccess: boolean
  errorMessage?: string | null
}

const STEPS: Array<{ key: keyof UploadStepperStatuses; label: string }> = [
  { key: 'upload', label: '1. Uploading Excel file…' },
  { key: 'detect', label: '2. Detecting Excel format…' },
  { key: 'validate', label: '3. Validating sheets and columns…' },
]

function StepIcon({ state, index }: { state: UploadStepState; index: number }) {
  if (state === 'completed') {
    return (
      <span
        aria-hidden="true"
        className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-success/40 bg-success/15 text-success transition-colors"
      >
        <Check className="h-3.5 w-3.5" />
      </span>
    )
  }
  if (state === 'active') {
    return (
      <span
        aria-hidden="true"
        className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-brand/40 bg-brand/15 text-brand transition-colors"
      >
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
      </span>
    )
  }
  if (state === 'failed') {
    return (
      <span
        aria-hidden="true"
        className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-danger/40 bg-danger/15 text-danger transition-colors"
      >
        <X className="h-3.5 w-3.5" />
      </span>
    )
  }
  return (
    <span
      aria-hidden="true"
      className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-border bg-surface-muted text-[11px] font-medium text-muted transition-colors"
    >
      {index + 1}
    </span>
  )
}

export function UploadProgressStepper({
  statuses,
  uploadPercent,
  isSuccess,
  errorMessage,
}: UploadProgressStepperProps) {
  const hasFailure =
    statuses.upload === 'failed' ||
    statuses.detect === 'failed' ||
    statuses.validate === 'failed'

  return (
    <div
      role="status"
      aria-live="polite"
      className="mx-auto w-full max-w-md space-y-3 rounded-lg border border-border bg-surface-muted/40 p-4"
    >
      <div className="flex items-start justify-between gap-2 text-left">
        <div>
          <h2 className="text-sm font-semibold text-text">Preparing your workbook…</h2>
          <p className="text-xs text-muted">
            Checking your Excel file. This usually takes a few seconds.
          </p>
        </div>
        {isSuccess ? (
          <Badge variant="success" className="shrink-0 px-2 py-0.5 text-[11px]">
            Completed
          </Badge>
        ) : hasFailure ? (
          <Badge variant="danger" className="shrink-0 px-2 py-0.5 text-[11px]">
            Failed
          </Badge>
        ) : (
          <Badge variant="info" className="shrink-0 px-2 py-0.5 text-[11px]">
            In progress
          </Badge>
        )}
      </div>

      <ol className="space-y-0">
        {STEPS.map((step, index) => {
          const state = statuses[step.key]
          const isLast = index === STEPS.length - 1
          const isUploadActive = step.key === 'upload' && state === 'active'

          return (
            <li key={step.key} className="flex gap-3">
              <div className="flex flex-col items-center">
                <StepIcon state={state} index={index} />
                {!isLast ? (
                  <span
                    aria-hidden="true"
                    className={[
                      'my-1 w-px flex-1 min-h-3 transition-colors',
                      state === 'completed' ? 'bg-success/50' : 'bg-border',
                    ].join(' ')}
                  />
                ) : null}
              </div>

              <div
                className={[
                  'mb-2 flex-1 rounded-lg px-2.5 py-1 text-xs transition-all',
                  state === 'active'
                    ? 'border border-brand/35 bg-brand/10'
                    : state === 'failed'
                      ? 'border border-danger/35 bg-danger/10'
                      : 'border border-transparent',
                ].join(' ')}
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={[
                      'font-medium transition-colors',
                      state === 'active' || state === 'completed'
                        ? 'text-text'
                        : state === 'failed'
                          ? 'text-danger'
                          : 'text-muted',
                    ].join(' ')}
                  >
                    {step.label}
                  </span>
                  {isUploadActive ? (
                    <span className="font-medium text-text">{uploadPercent ?? 0}%</span>
                  ) : null}
                </div>

                {isUploadActive ? (
                  <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-surface">
                    <div
                      className="h-full bg-brand transition-all duration-150"
                      style={{ width: `${uploadPercent ?? 0}%` }}
                    />
                  </div>
                ) : null}

                {state === 'failed' && errorMessage ? (
                  <p className="mt-1 text-[11px] text-danger">{errorMessage}</p>
                ) : null}
              </div>
            </li>
          )
        })}
      </ol>

      {isSuccess ? (
        <p className="rounded-md border border-success/30 bg-success/10 px-3 py-1.5 text-center text-xs font-medium text-success">
          Workbook uploaded and validated successfully.
        </p>
      ) : null}
    </div>
  )
}

