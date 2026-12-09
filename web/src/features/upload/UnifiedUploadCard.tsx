import {
  useEffect,
  useRef,
  useState,
  type DragEvent,
} from 'react'
import { useMutation } from '@tanstack/react-query'
import { Download, FileSpreadsheet, Loader2, Upload, X } from 'lucide-react'
import { useNavigate } from 'react-router'
import {
  clearActiveUpload,
  getActiveUpload,
  setActiveUpload,
} from '@/features/upload/activeUploadStorage'
import {
  getAutoGenerateRepliesPreference,
  setAutoGenerateRepliesPreference,
} from '@/features/upload/autoRepliesStorage'
import { formatFileSize, validateExcelFile } from '@/features/upload/fileValidation'
import { ProcessingOptionsCard } from '@/features/upload/ProcessingOptionsCard'
import { UploadInspectionSummary } from '@/features/upload/UploadInspectionSummary'
import { UploadProgressStepper } from '@/features/upload/UploadProgressStepper'
import { getUploadStepperStatuses } from '@/features/upload/uploadStepperStatus'
import { useUploadWorkflowTracking } from '@/features/upload/useUploadWorkflowTracking'
import { WorkflowProgressPanel } from '@/features/upload/WorkflowProgressPanel'
import type { ApiError } from '@/shared/api/errors'
import {
  downloadResponseTemplate,
  startResponseUpload,
  uploadResponseWorkbook,
} from '@/shared/api/responses'
import type { ResponseUploadCreated, ResponseUploadStartRequest } from '@/shared/api/types'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { saveBlob } from '@/shared/utils/saveBlob'

const MIN_PROGRESS_DISPLAY_MS = 1_800
const MIN_TRACKING_COMPLETE_MS = 900

interface UnifiedUploadCardProps {
  onJobStarted?: (reviewIntelligenceJobId: string) => void
  onActiveUploadChange?: (isActive: boolean) => void
  onBusyChange?: (isBusy: boolean) => void
}

export function UnifiedUploadCard({
  onJobStarted,
  onActiveUploadChange,
  onBusyChange,
}: UnifiedUploadCardProps) {
  const navigate = useNavigate()
  const [resumedUpload, setResumedUpload] = useState(() => getActiveUpload())
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [validationError, setValidationError] = useState<ApiError | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [uploadPercent, setUploadPercent] = useState<number | null>(null)
  const [inspected, setInspected] = useState<ResponseUploadCreated | null>(null)
  const [visualStage, setVisualStage] = useState<2 | 3 | 4>(2)
  const [minDisplayElapsed, setMinDisplayElapsed] = useState(false)
  const uploadStartedAtRef = useRef<number | null>(null)
  const [trackingUploadId, setTrackingUploadId] = useState<string | null>(
    () => getActiveUpload()?.uploadId ?? null,
  )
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
      if (
        data.review_intelligence_job_id &&
        variables.options.mode !== 'replies' &&
        !variables.options.auto_generate_replies
      ) {
        onJobStarted?.(data.review_intelligence_job_id)
      }
      if (data.response_job_id) {
        void navigate(`/responses?job=${encodeURIComponent(data.response_job_id)}`)
        return
      }
      if (data.detected_kind === 'agent3_export') {
        if (variables.options.mode === 'replies') {
          void navigate('/responses?alreadyResponded=1')
          return
        }
        if (data.review_intelligence_job_id) {
          void navigate(`/results/${encodeURIComponent(data.review_intelligence_job_id)}`)
          return
        }
      }
      if (variables.options.auto_generate_replies) {
        const fileMeta = {
          uploadId: data.upload_id,
          filename: selectedFile?.name ?? resumedUpload?.filename ?? 'reviews.xlsx',
          fileSize: selectedFile?.size ?? resumedUpload?.fileSize ?? 0,
          reviewIntelligenceJobId: data.review_intelligence_job_id ?? null,
          startedAt: new Date().toISOString(),
        }
        setActiveUpload(fileMeta)
        setResumedUpload(fileMeta)
        setTrackingUploadId(data.upload_id)
      } else if (data.review_intelligence_job_id) {
        void navigate(`/results/${encodeURIComponent(data.review_intelligence_job_id)}`)
      }
    },
  })

  const uploadMutation = useMutation({
    mutationFn: ({ file }: { file: File }) =>
      uploadResponseWorkbook(file, (percent) => setUploadPercent(percent)),
    onMutate: () => {
      uploadStartedAtRef.current = Date.now()
      setVisualStage(2)
      setMinDisplayElapsed(false)
      setUploadPercent(0)
      setInspected(null)
      setTrackingUploadId(null)
    },
    onSuccess: (data) => {
      setUploadPercent(100)
      setInspected(data)
    },
  })

  const {
    statusQuery,
    trackedStatus,
    analyzingJob,
    analyzedCount,
    analyzingPercent,
    responseJob,
    generatedCount,
    responsePercent,
    isAgent3Completed,
  } = useUploadWorkflowTracking(trackingUploadId)

  useEffect(() => {
    if (isAgent3Completed && trackedStatus?.review_intelligence_job_id) {
      onJobStarted?.(trackedStatus.review_intelligence_job_id)
    }
  }, [isAgent3Completed, onJobStarted, trackedStatus?.review_intelligence_job_id])

  useEffect(() => {
    if (trackedStatus?.status === 'failed') {
      clearActiveUpload()
    }
  }, [trackedStatus?.status])

  const isTrackingNotFound = statusQuery.isError && statusQuery.error.status === 404

  useEffect(() => {
    if (isTrackingNotFound) {
      clearActiveUpload()
    }
  }, [isTrackingNotFound])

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
    clearActiveUpload()
    const responseJobId = trackedStatus.response_job_id
    const timerId = window.setTimeout(() => {
      void navigate(`/responses?job=${encodeURIComponent(responseJobId)}`)
    }, MIN_TRACKING_COMPLETE_MS)
    return () => window.clearTimeout(timerId)
  }, [navigate, trackedStatus?.response_job_id, trackedStatus?.status])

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
    clearActiveUpload()
    uploadStartedAtRef.current = null
    setResumedUpload(null)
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

  const displayedFile = selectedFile
    ? { name: selectedFile.name, size: selectedFile.size }
    : resumedUpload && !isTrackingNotFound
      ? { name: resumedUpload.filename, size: resumedUpload.fileSize }
      : null
  const displayedError =
    validationError ??
    uploadMutation.error ??
    startMutation.error ??
    (isTrackingNotFound ? null : statusQuery.error) ??
    null
  const isUploading = uploadMutation.isPending
  const isTracking =
    Boolean(trackingUploadId) && !isTrackingNotFound && trackedStatus?.status !== 'failed'
  const isProcessingWorkflow = isTracking || startMutation.isPending
  const includesReplyStep =
    isTracking || Boolean(startMutation.variables?.options.auto_generate_replies)
  const isBusy = isUploading || isProcessingWorkflow

  useEffect(() => {
    onActiveUploadChange?.(isProcessingWorkflow)
  }, [isProcessingWorkflow, onActiveUploadChange])

  useEffect(() => {
    onBusyChange?.(isBusy)
  }, [isBusy, onBusyChange])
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
          !displayedFile ? 'justify-center' : 'justify-start',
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

        {displayedFile ? (
          <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-surface-muted px-3 py-2 text-sm">
            <div className="flex min-w-0 items-center gap-2.5">
              <FileSpreadsheet className="h-4 w-4 shrink-0 text-brand" aria-hidden="true" />
              <span className="truncate font-medium text-text">{displayedFile.name}</span>
              {displayedFile.size > 0 ? (
                <span className="shrink-0 text-xs text-muted">
                  {formatFileSize(displayedFile.size)}
                </span>
              ) : null}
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
              <UploadInspectionSummary
                inspected={inspected}
                isTracking={isTracking}
                isStarting={startMutation.isPending}
                onStart={(mode) =>
                  startMutation.mutate({ uploadId: inspected.upload_id, options: { mode } })
                }
                onChooseAnotherFile={handleResetFile}
              />
            ) : null}
          </div>
        ) : null}

        {isProcessingWorkflow ? (
          <WorkflowProgressPanel
            trackedStatus={trackedStatus}
            isTracking={isTracking}
            isStarting={startMutation.isPending}
            includesReplyStep={includesReplyStep}
            isAgent3Completed={isAgent3Completed}
            analyzingJob={analyzingJob}
            analyzedCount={analyzedCount}
            analyzingPercent={analyzingPercent}
            responseJob={responseJob}
            generatedCount={generatedCount}
            responsePercent={responsePercent}
          />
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
}
