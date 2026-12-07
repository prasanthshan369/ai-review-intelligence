import { isRouteErrorResponse, Link, useRouteError } from 'react-router'
import { isApiError, type ApiError } from '@/shared/api/errors'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'

function normalizeRouteError(routeError: unknown): ApiError {
  if (isApiError(routeError)) {
    return routeError
  }
  if (isRouteErrorResponse(routeError)) {
    const message = routeError.statusText || 'Route error'
    return { status: routeError.status, message }
  }
  if (routeError instanceof Error && routeError.message) {
    return { message: routeError.message }
  }
  return { message: 'An unexpected error occurred' }
}

export function RouteErrorPage() {
  const routeError = useRouteError()
  const apiError = normalizeRouteError(routeError)

  return (
    <div className="mx-auto max-w-2xl space-y-4 p-6">
      <ErrorMessage title="Unable to display page" error={apiError} />
      <Link
        to="/"
        className="inline-block rounded text-sm font-medium text-brand underline underline-offset-4 hover:text-brand-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
      >
        Back to Upload
      </Link>
    </div>
  )
}
