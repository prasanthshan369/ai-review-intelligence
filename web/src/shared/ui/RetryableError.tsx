import { RotateCw } from 'lucide-react'
import { isRetryableError, type ApiError } from '@/shared/api/errors'
import { Button } from '@/shared/ui/Button'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'

interface RetryableErrorProps {
  error: ApiError
  title?: string
  onRetry: () => void
  isRetrying?: boolean
}

export function RetryableError({
  error,
  title,
  onRetry,
  isRetrying = false,
}: RetryableErrorProps) {
  return (
    <div className="space-y-3">
      <ErrorMessage error={error} title={title} />
      {isRetryableError(error) ? (
        <div className="flex justify-end">
          <Button variant="secondary" onClick={onRetry} disabled={isRetrying}>
            <RotateCw
              className={`h-4 w-4 ${isRetrying ? 'animate-spin' : ''}`}
              aria-hidden="true"
            />
            Retry
          </Button>
        </div>
      ) : null}
    </div>
  )
}
