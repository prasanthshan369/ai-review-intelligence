import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type DragEvent,
} from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Download,
  ExternalLink,
  FileSpreadsheet,
  Loader2,
  MessageSquareReply,
  Upload,
  X,
} from 'lucide-react'
import { Link, useNavigate } from 'react-router'
import { useJobStatus } from '@/features/jobs/useJobStatus'
import {
  getAutoGenerateRepliesPreference,
  setAutoGenerateRepliesPreference,
} from '@/features/upload/autoRepliesStorage'
import { formatFileSize, validateExcelFile } from '@/features/upload/fileValidation'
import { ProcessingOptionsCard } from '@/features/upload/ProcessingOptionsCard'
import {
  UploadProgressStepper,
  type UploadStepperStatuses,
} from '@/features/upload/UploadProgressStepper'
import type { ApiError } from '@/shared/api/errors'
import { responseKeys } from '@/shared/api/queryKeys'
import {
  downloadResponseTemplate,
  getResponseUploadStatus,
  startResponseUpload,
  uploadResponseWorkbook,
} from '@/shared/api/responses'
import type { ResponseUploadCreated, ResponseUploadStartRequest } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { saveBlob } from '@/shared/utils/saveBlob'

const POLL_INTERVAL_MS = 2_000
const MIN_PROGRESS_DISPLAY_MS = 1_800
const MIN_TRACKING_COMPLETE_MS = 900

export interface UnifiedUploadCardHandle {
  submitSampleFile: (file: File) => void
}

interface UnifiedUploadCardProps {
  onJobStarted?: (reviewIntelligenceJobId: string) => void
}

function getUploadStepperStatuses({
  isUploading,
  uploadPercent,
  inspected,
  visualStage,
  uploadError,
}: {
  isUploading: boolean
  uploadPercent: number | null
  inspected: ResponseUploadCreated | null
  visualStage: 2 | 3 | 4
  uploadError: ApiError | null
}): UploadStepperStatuses {
  if (inspected && !isUploading) {
    if (visualStage === 2) {
      return { upload: 'completed', detect: 'active', validate: 'pending' }
    }
    if (visualStage === 3) {
      return { upload: 'completed', detect: 'completed', validate: 'active' }
    }
    return { upload: 'completed', detect: 'completed', validate: 'completed' }
  }
  if (uploadError) {
    if (uploadError.missingColumns?.length || uploadError.status === 422) {
      return { upload: 'completed', detect: 'completed', validate: 'failed' }
    }
    if ((uploadPercent ?? 0) >= 100) {
      return { upload: 'completed', detect: 'failed', validate: 'pending' }
    }
    return { upload: 'failed', detect: 'pending', validate: 'pending' }
  }
  if (isUploading && (uploadPercent ?? 0) >= 100) {
    return { upload: 'completed', detect: 'active', validate: 'pending' }
  }
  return { upload: 'active', detect: 'pending', validate: 'pending' }
}

export const UnifiedUploadCard = forwardRef<UnifiedUploadCardHandle, UnifiedUploadCardProps>(
  function UnifiedUploadCard({ onJobStarted }, ref) {
  const navigate = useNavigate()
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [validationError, setValidationError] = useState<ApiError | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [uploadPercent, setUploadPercent] = useState<number | null>(null)
  const [inspected, setInspected] = useState<ResponseUploadCreated | null>(null)
  const [visualStage, setVisualStage] = useState<2 | 3 | 4>(2)
  const [minDisplayElapsed, setMinDisplayElapsed] = useState(false)
  const uploadStartedAtRef = useRef<number | null>(null)
  const [trackingUploadId, setTrackingUploadId] = useState<string | null>(null)
  const [autoGenerateReplies, setAutoGenerateReplies] = useState<boolean>(() =>
    getAutoGenerateRepliesPreference(),
  )

  const templateMutation = useMutation({
    mutationFn: () => downloadResponseTemplate(),
    onSuccess: ({ blob, filename }) => saveBlob(blob, filename),
  })

  const startMutation = useMutation({
    mutationFn: ({
      uploadId,
      options,
    }: {
      uploadId: string
      options: Partial<ResponseUploadStartRequest>
    }) => startResponseUpload(uploadId, options),
    onSuccess: (data, variables) => {
      if (data.review_intelligence_job_id) {
        onJobStarted?.(data.review_intelligence_job_id)
      }
      if (data.response_job_id) {
        void navigate(`/responses?job=${encodeURIComponent(data.response_job_id)}`)
        return
      }
      if (data.detected_kind === 'agent3_export' && data.review_intelligence_job_id) {
        void navigate(`/results/${encodeURIComponent(data.review_intelligence_job_id)}`)
        return
      }
      if (variables.options.auto_generate_replies) {
        setTrackingUploadId(data.upload_id)
      } else if (data.review_intelligence_job_id) {
        void navigate(`/results/${encodeURIComponent(data.review_intelligence_job_id)}`)
      }
    },
  })

  const uploadMutation = useMutation({
    mutationFn: ({ file }: { file: File; demo?: boolean }) =>
      uploadResponseWorkbook(file, (percent) => setUploadPercent(percent)),
    onMutate: () => {
      uploadStartedAtRef.current = Date.now()
      setVisualStage(2)
      setMinDisplayElapsed(false)
      setUploadPercent(0)
      setInspected(null)
      setTrackingUploadId(null)
    },
    onSuccess: (data, variables) => {
      setUploadPercent(100)
      setInspected(data)
      if (variables.demo) {
        startMutation.mutate({
          uploadId: data.upload_id,
          options: { auto_generate_replies: false, demo: true },
        })
      }
    },
  })

  const statusQuery = useQuery({
    queryKey: responseKeys.upload(trackingUploadId ?? ''),
    queryFn: () => getResponseUploadStatus(trackingUploadId ?? ''),
    enabled: Boolean(trackingUploadId),
    refetchInterval: (query) => {
      if (query.state.status === 'error') return false
      const st = query.state.data?.status
      return st === 'ready' || st === 'analyzing' || st === 'generating'
        ? POLL_INTERVAL_MS
        : false
    },
  })

  const trackedStatus = statusQuery.data
  const analyzingJobQuery = useJobStatus(
    trackedStatus?.status === 'analyzing'
      ? (trackedStatus.review_intelligence_job_id ?? null)
      : null,
  )
  const analyzingJob = analyzingJobQuery.data
  const analyzedCount = analyzingJob ? analyzingJob.succeeded + analyzingJob.failed : 0

  useEffect(() => {
    if (!inspected || uploadMutation.isPending || minDisplayElapsed) {
      return
    }
    const elapsed = uploadStartedAtRef.current ? Date.now() - uploadStartedAtRef.current : 0
    const remaining = Math.max(0, MIN_PROGRESS_DISPLAY_MS - elapsed)
    const stageThreeDelay = Math.min(450, Math.round(remaining * 0.28))
    const stageDoneDelay = Math.min(900, Math.round(remaining * 0.56))

    const stageThreeTimer = window.setTimeout(() => {
      setVisualStage(3)
    }, stageThreeDelay)
    const stageDoneTimer = window.setTimeout(() => {
      setVisualStage(4)
    }, stageDoneDelay)
    const readyTimer = window.setTimeout(() => {
      setMinDisplayElapsed(true)
    }, remaining)

    return () => {
      window.clearTimeout(stageThreeTimer)
      window.clearTimeout(stageDoneTimer)
      window.clearTimeout(readyTimer)
    }
  }, [inspected, minDisplayElapsed, uploadMutation.isPending])

  useEffect(() => {
    if (!trackedStatus?.response_job_id || trackedStatus.status !== 'completed') {
      return
    }
    const responseJobId = trackedStatus.response_job_id
    const timerId = window.setTimeout(() => {
      void navigate(`/responses?job=${encodeURIComponent(responseJobId)}`)
    }, MIN_TRACKING_COMPLETE_MS)
    return () => window.clearTimeout(timerId)
  }, [navigate, trackedStatus?.response_job_id, trackedStatus?.status])

  useImperativeHandle(
    ref,
    () => ({
      submitSampleFile: (file: File) => {
        uploadMutation.reset()
        startMutation.reset()
        setValidationError(null)
        setSelectedFile(file)
        uploadMutation.mutate({ file, demo: true })
      },
    }),
    // Mutations are stable across renders in TanStack Query.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  )

  function handleSelectFile(file: File | undefined) {
    if (!file || uploadMutation.isPending || trackingUploadId) {
      return
    }
    uploadMutation.reset()
    startMutation.reset()
    setInspected(null)
    setVisualStage(2)
    setMinDisplayElapsed(false)
    setTrackingUploadId(null)

    const fileError = validateExcelFile(file)
    setSelectedFile(file)
    setValidationError(fileError)
    if (!fileError) {
      uploadMutation.mutate({ file })
    }
  }

  function handleResetFile() {
    uploadMutation.reset()
    startMutation.reset()
    uploadStartedAtRef.current = null
    setSelectedFile(null)
    setValidationError(null)
    setUploadPercent(null)
    setInspected(null)
    setVisualStage(2)
    setMinDisplayElapsed(false)
    setTrackingUploadId(null)
  }

  function handleToggleAutoReplies(checked: boolean) {
    setAutoGenerateReplies(checked)
    setAutoGenerateRepliesPreference(checked)
  }

  function handleDragOver(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    if (!uploadMutation.isPending && !trackingUploadId) {
      setIsDragging(true)
    }
  }

  function handleDragLeave() {
    setIsDragging(false)
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    setIsDragging(false)
    if (uploadMutation.isPending || trackingUploadId) {
      return
    }
    handleSelectFile(event.dataTransfer.files[0])
  }

  const displayedError =
    validationError ?? uploadMutation.error ?? startMutation.error ?? statusQuery.error ?? null
  const isUploading = uploadMutation.isPending
  const isTracking = Boolean(trackingUploadId) && trackedStatus?.status !== 'failed'
  const isProcessingWorkflow = isTracking || startMutation.isPending
  const includesReplyStep =
    isTracking || Boolean(startMutation.variables?.options.auto_generate_replies)
  const isBusy = isUploading || isProcessingWorkflow
  const stepperStatuses = getUploadStepperStatuses({
    isUploading,
    uploadPercent,
    inspected,
    visualStage,
    uploadError: uploadMutation.error,
  })
  const showProgressCard =
    !isProcessingWorkflow &&
    (isUploading || Boolean(uploadMutation.error) || (Boolean(inspected) && !minDisplayElapsed))
  const showDetailsCard =
    !isUploading && Boolean(inspected) && minDisplayElapsed && !isProcessingWorkflow
  const warnings = inspected?.warnings ?? []
  const rowErrors = inspected?.row_errors ?? []

  return (
    <Card className="flex h-full flex-col">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-text">
            Upload Reviews Workbook
          </h1>
          <p className="mt-0.5 text-sm text-muted">
            Upload a raw review <code className="rounded bg-surface-muted px-1 py-0.5 text-xs text-text">.xlsx</code>{' '}
            file or an exported analysis workbook (up to 5 MB). Format is detected automatically.
          </p>
        </div>
        <Button
          type="button"
          variant="primary"
          size="sm"
          onClick={() => templateMutation.mutate()}
          disabled={templateMutation.isPending}
          className="shrink-0"
        >
          {templateMutation.isPending ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <Download className="h-4 w-4" aria-hidden="true" />
          )}
          Download sample workbook
        </Button>
      </div>

      <div
        className={[
          'mx-auto mt-3 flex w-full max-w-2xl flex-1 flex-col gap-3 py-1',
          !selectedFile ? 'justify-center' : 'justify-start',
        ].join(' ')}
      >
        <input
          id="excel-upload-input"
          type="file"
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          disabled={isBusy}
          className="sr-only"
          onChange={(event) => {
            handleSelectFile(event.target.files?.[0])
            event.target.value = ''
          }}
        />

        {selectedFile ? (
          <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-surface-muted px-3 py-2 text-sm">
            <div className="flex min-w-0 items-center gap-2.5">
              <FileSpreadsheet className="h-4 w-4 shrink-0 text-brand" aria-hidden="true" />
              <span className="truncate font-medium text-text">{selectedFile.name}</span>
              <span className="shrink-0 text-xs text-muted">{formatFileSize(selectedFile.size)}</span>
            </div>
            <div className="flex shrink-0 items-center gap-1.5">
              <label
                htmlFor="excel-upload-input"
                aria-disabled={isBusy}
                className={[
                  'inline-flex cursor-pointer items-center rounded-md px-2 py-1 text-xs font-medium text-brand transition-colors hover:bg-brand/10',
                  isBusy ? 'pointer-events-none opacity-50' : '',
                ].join(' ')}
              >
                Replace
              </label>
              <button
                type="button"
                onClick={handleResetFile}
                disabled={isBusy}
                aria-label="Remove selected file"
                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-muted transition-colors hover:bg-surface hover:text-text disabled:cursor-not-allowed disabled:opacity-50"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                Remove
              </button>
            </div>
          </div>
        ) : (
          <label
            htmlFor="excel-upload-input"
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            className={[
              // Grows with the card but is capped so it doesn't become a large empty box.
              'group flex min-h-48 max-h-80 flex-1 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-6 text-center transition-colors',
              'focus-within:ring-2 focus-within:ring-focus-ring focus-within:ring-offset-2 focus-within:ring-offset-surface',
              isBusy ? 'cursor-not-allowed opacity-60' : '',
              isDragging
                ? 'border-brand bg-brand/10'
                : 'border-brand/25 bg-surface-muted hover:border-brand/50',
            ].join(' ')}
          >
            <div
              className={[
                'flex h-12 w-12 items-center justify-center rounded-full bg-brand/10 text-brand transition-transform',
                isDragging ? 'upload-icon-lift' : 'upload-icon-float',
              ].join(' ')}
            >
              <Upload className="h-5 w-5" aria-hidden="true" />
            </div>
            <span className="mt-3 text-sm font-medium text-text">
              Drop an Excel (.xlsx) file here, or click to browse
            </span>
            <span className="mt-1 text-xs text-muted">
              Supports raw review sheets and exported analysis workbooks · Maximum file size: 5 MB
            </span>
          </label>
        )}

        {showProgressCard || showDetailsCard ? (
          <div
            className={
              showProgressCard && !showDetailsCard
                ? 'flex flex-1 items-center justify-center'
                : 'space-y-3 rounded-lg border border-border bg-surface-muted/50 p-3.5'
            }
          >
            {showProgressCard ? (
              <UploadProgressStepper
                statuses={stepperStatuses}
                uploadPercent={uploadPercent}
                isSuccess={Boolean(inspected) && !isUploading && visualStage === 4}
                errorMessage={uploadMutation.error?.message ?? null}
              />
            ) : null}
            {showDetailsCard && inspected ? (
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
                        onClick={() =>
                          startMutation.mutate({
                            uploadId: inspected.upload_id,
                            options: { mode: 'view' },
                          })
                        }
                        disabled={startMutation.isPending}
                      >
                        {startMutation.isPending ? (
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
                        onClick={() =>
                          startMutation.mutate({
                            uploadId: inspected.upload_id,
                            options: { mode: 'replies' },
                          })
                        }
                        disabled={startMutation.isPending}
                      >
                        {startMutation.isPending ? (
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        ) : (
                          <MessageSquareReply className="h-4 w-4" aria-hidden="true" />
                        )}
                        Generate Replies
                      </Button>
                    </div>
                    <button
                      type="button"
                      onClick={handleResetFile}
                      disabled={startMutation.isPending}
                      className="w-full py-1 text-center text-xs font-medium text-muted transition-colors hover:text-text disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      Choose another file
                    </button>
                  </div>
                ) : null}
              </>
            ) : null}
          </div>
        ) : null}

        {isProcessingWorkflow ? (
          <div className="flex flex-1 items-center justify-center">
            <div
              role="status"
              aria-live="polite"
              className="mx-auto w-full max-w-md space-y-3 rounded-lg border border-border bg-surface-muted/50 p-4 text-xs"
            >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h2 className="text-sm font-semibold text-text">
                          {trackedStatus?.status === 'completed'
                            ? 'Processing complete'
                            : 'Processing your reviews…'}
                        </h2>
                        <p className="text-xs text-muted">
                          {trackedStatus?.status === 'generating'
                            ? 'Generating personalised AI replies…'
                            : trackedStatus?.status === 'completed'
                              ? 'Review analysis and AI replies are ready.'
                              : 'Analysing sentiment, attributes, and preparing replies.'}
                        </p>
                      </div>
                      {trackedStatus?.status === 'completed' ? (
                        <Badge variant="success" className="shrink-0 px-2 py-0.5 text-[11px]">
                          Completed
                        </Badge>
                      ) : (
                        <Badge variant="info" className="shrink-0 px-2 py-0.5 text-[11px]">
                          In progress
                        </Badge>
                      )}
                    </div>

                    <ol className="space-y-0">
                      {/* Step 1: Review Analysis */}
                      <li className="flex gap-3">
                        <div className="flex flex-col items-center">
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
                          {includesReplyStep ? (
                            <span
                              aria-hidden="true"
                              className={[
                                'my-1 min-h-3 w-px flex-1 transition-colors',
                                trackedStatus?.status === 'generating' ||
                                trackedStatus?.status === 'completed'
                                  ? 'bg-success/50'
                                  : 'bg-border',
                              ].join(' ')}
                            />
                          ) : null}
                        </div>

                        <div
                          className={[
                            'mb-2 flex-1 rounded-lg px-2.5 py-1.5',
                            trackedStatus?.status !== 'generating' &&
                            trackedStatus?.status !== 'completed'
                              ? 'border border-brand/35 bg-brand/10'
                              : 'border border-transparent',
                          ].join(' ')}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-text">1. Review Analysis</span>
                            {trackedStatus?.status === 'generating' &&
                            trackedStatus.review_intelligence_job_id ? (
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
                            <div className="mt-1.5 space-y-1">
                              <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface">
                                {analyzingJob && analyzingJob.total > 0 ? (
                                  <div
                                    className="h-full bg-brand transition-all duration-300"
                                    style={{
                                      width: `${Math.max(8, Math.min(100, Math.round((analyzedCount / analyzingJob.total) * 100)))}%`,
                                    }}
                                  />
                                ) : (
                                  <div className="h-full w-1/3 animate-pulse rounded-full bg-brand" />
                                )}
                              </div>
                              <p className="text-[11px] text-muted">
                                {startMutation.isPending && !isTracking
                                  ? 'Starting analysis…'
                                  : analyzingJob && analyzingJob.total > 0
                                    ? `Analysing reviews… (${analyzedCount}/${analyzingJob.total})`
                                    : 'Analysing reviews…'}
                              </p>
                            </div>
                          ) : null}
                        </div>
                      </li>

                      {/* Step 2: AI Reply Generation */}
                      {includesReplyStep ? (
                        <li className="flex gap-3">
                          <div className="flex flex-col items-center">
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
                          </div>

                          <div
                            className={[
                              'flex-1 rounded-lg px-2.5 py-1.5',
                              trackedStatus?.status === 'generating'
                                ? 'border border-brand/35 bg-brand/10'
                                : 'border border-transparent',
                            ].join(' ')}
                          >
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
                            {trackedStatus?.status === 'generating' ? (
                              <div className="mt-1.5 space-y-1">
                                <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface">
                                  <div className="h-full w-2/3 animate-pulse rounded-full bg-brand" />
                                </div>
                                <p className="text-[11px] text-muted">
                                  Generating personalised replies & checking brand voice…
                                </p>
                              </div>
                            ) : null}
                          </div>
                        </li>
                      ) : null}
                    </ol>

                    {trackedStatus?.status === 'completed' ? (
                      <p className="rounded-md border border-success/30 bg-success/10 px-3 py-1.5 text-center text-xs font-medium text-success">
                        All done! Opening Replies & Approvals…
                      </p>
                    ) : null}
            </div>
          </div>
        ) : null}

        {showDetailsCard && !isTracking && inspected?.detected_kind === 'raw_reviews' ? (
          <ProcessingOptionsCard
            autoGenerateReplies={autoGenerateReplies}
            onToggleAutoReplies={handleToggleAutoReplies}
            onStartAnalysis={() =>
              startMutation.mutate({
                uploadId: inspected.upload_id,
                options: { auto_generate_replies: autoGenerateReplies },
              })
            }
            onChooseAnotherFile={handleResetFile}
            isStarting={startMutation.isPending}
          />
        ) : null}

      {trackedStatus?.status === 'failed' ? (
        <ErrorMessage
          title="Processing failed"
          error={{ message: trackedStatus.error ?? 'Processing failed without details.' }}
        />
      ) : null}

      {displayedError ? (
        <div className="space-y-2">
          <ErrorMessage title="Upload failed" error={displayedError} />
          {displayedError.missingColumns && displayedError.missingColumns.length > 0 ? (
            <div className="rounded-lg border border-border bg-surface-muted p-3 text-xs text-text">
              <p className="font-semibold">Missing required columns:</p>
              <ul className="mt-1 list-inside list-disc text-muted">
                {displayedError.missingColumns.map((col) => (
                  <li key={col}>{col}</li>
                ))}
              </ul>
              <button
                type="button"
                onClick={() => templateMutation.mutate()}
                className="mt-2 font-medium text-brand underline-offset-2 hover:underline"
              >
                Download sample template
              </button>
            </div>
          ) : null}
        </div>
      ) : null}
      </div>
    </Card>
  )
})
