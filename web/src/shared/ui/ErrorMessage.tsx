import { AlertCircle } from 'lucide-react'
import type { ApiError } from '@/shared/api/errors'
import { Badge } from '@/shared/ui/Badge'

interface ErrorMessageProps {
  error: ApiError
  title?: string
}

export function ErrorMessage({ error, title }: ErrorMessageProps) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-danger/30 bg-danger/10 p-4 text-sm text-text"
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-danger" aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {title ? <h2 className="font-semibold text-text">{title}</h2> : null}
            {error.status !== undefined ? (
              <Badge variant="danger" className="px-2 py-0.5 font-mono">
                HTTP {error.status}
              </Badge>
            ) : null}
          </div>
          <p className={title ? 'mt-1 text-danger' : 'font-medium text-danger'}>
            {error.message}
          </p>
          {error.rowErrors && error.rowErrors.length > 0 ? (
            <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-danger">
              {error.rowErrors.map((rowErr) => (
                <li key={`${rowErr.row_number}-${rowErr.review_id ?? ''}`}>
                  Row {rowErr.row_number}
                  {rowErr.review_id ? ` (${rowErr.review_id})` : ''}: {rowErr.reason}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </div>
    </div>
  )
}
