import { useState, type DragEvent, type FormEvent } from 'react'
import { FileSpreadsheet, Loader2, Upload } from 'lucide-react'
import { formatFileSize, validateExcelFile } from '@/features/upload/fileValidation'
import type { ApiError } from '@/shared/api/errors'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'

interface UploadFormProps {
  onSubmitFile: (file: File) => void
  isPending: boolean
  uploadPercent: number | null
  error: ApiError | null
  onClearError: () => void
}

export function UploadForm({
  onSubmitFile,
  isPending,
  uploadPercent,
  error,
  onClearError,
}: UploadFormProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [validationError, setValidationError] = useState<ApiError | null>(null)
  const [isDragging, setIsDragging] = useState(false)

  function handleSelectFile(file: File | undefined) {
    if (!file) {
      return
    }
    onClearError()
    const fileError = validateExcelFile(file)
    setSelectedFile(file)
    setValidationError(fileError)
  }

  function handleDragOver(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    if (!isPending) {
      setIsDragging(true)
    }
  }

  function handleDragLeave() {
    setIsDragging(false)
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    setIsDragging(false)
    if (isPending) {
      return
    }
    handleSelectFile(event.dataTransfer.files[0])
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedFile || isPending) {
      return
    }
    const fileError = validateExcelFile(selectedFile)
    if (fileError) {
      setValidationError(fileError)
      return
    }
    setValidationError(null)
    onSubmitFile(selectedFile)
  }

  const displayedError = validationError ?? error
  const canSubmit = Boolean(selectedFile) && !validationError && !isPending

  return (
    <Card className="flex h-full flex-col">
      <h1 className="text-xl font-semibold tracking-tight text-text">
        Upload Reviews Workbook
      </h1>
      <p className="mt-1 text-sm text-muted">
        Upload an <code className="rounded bg-surface-muted px-1 py-0.5 text-xs text-text">.xlsx</code>{' '}
        file (up to 5 MB) to run the Review Sentiment &amp; Attribute Intelligence Agent.
      </p>

      <form
        onSubmit={handleSubmit}
        className="mx-auto mt-5 flex w-full max-w-2xl flex-1 flex-col justify-center gap-4 py-2"
      >
        <label
          htmlFor="excel-upload-input"
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={[
            // Grows with the card but is capped so it doesn't become a large empty box.
            'group flex min-h-48 max-h-80 flex-1 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition-colors',
            'focus-within:ring-2 focus-within:ring-focus-ring focus-within:ring-offset-2 focus-within:ring-offset-surface',
            isPending ? 'cursor-not-allowed opacity-60' : '',
            isDragging
              ? 'border-brand bg-brand/10'
              : 'border-brand/25 bg-surface-muted hover:border-brand/50',
          ].join(' ')}
        >
          <input
            id="excel-upload-input"
            type="file"
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            disabled={isPending}
            className="sr-only"
            onChange={(event) => {
              handleSelectFile(event.target.files?.[0])
              // Allow re-selecting the same path after fixing file contents.
              event.target.value = ''
            }}
          />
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
          <span className="mt-1 text-xs text-muted">Supports .xlsx · Maximum file size: 5 MB</span>
        </label>

        {selectedFile ? (
          <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-surface-muted px-3 py-2 text-sm">
            <div className="flex min-w-0 items-center gap-2">
              <FileSpreadsheet className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
              <span className="truncate font-medium text-text">{selectedFile.name}</span>
            </div>
            <span className="shrink-0 text-xs text-muted">
              {formatFileSize(selectedFile.size)}
            </span>
          </div>
        ) : null}

        {isPending ? (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs font-medium text-text">
              <span>Uploading workbook…</span>
              <span>{uploadPercent ?? 0}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-surface-muted">
              <div
                className="h-full bg-brand transition-all duration-150"
                style={{ width: `${uploadPercent ?? 0}%` }}
              />
            </div>
          </div>
        ) : null}

        {displayedError ? <ErrorMessage error={displayedError} /> : null}

        <div className="flex items-center justify-end">
          <Button type="submit" disabled={!canSubmit}>
            {isPending ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Uploading ({uploadPercent ?? 0}%)…
              </>
            ) : (
              <>
                <Upload className="h-4 w-4" aria-hidden="true" />
                Upload &amp; Analyze
              </>
            )}
          </Button>
        </div>
      </form>
    </Card>
  )
}
