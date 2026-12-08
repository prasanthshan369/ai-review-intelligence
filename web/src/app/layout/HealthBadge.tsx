import { AlertCircle, AlertTriangle, CheckCircle2, RotateCcw } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { showHealthyStatus } from '@/app/layout/healthStatus'
import { getHealth } from '@/shared/api/health'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'

/**
 * Industry-standard service status: nothing is shown while the API is healthy (health
 * checks are for ops/monitoring); users only see an indicator when something is wrong.
 */
export function HealthBadge() {
  const { data, error, isError, isPending, refetch, isFetching } = useQuery({
    queryKey: ['health'],
    queryFn: getHealth,
    // Poll faster while unhealthy so the indicator clears soon after recovery.
    refetchInterval: (query) => (query.state.status === 'error' ? 10_000 : 30_000),
  })

  if (isPending) {
    return null
  }

  if (isError || data.database === 'error') {
    const message = isError
      ? `Service unavailable: ${error.message}`
      : 'Service degraded: database check failed'
    return (
      <div role="status" className="flex items-center gap-1.5">
        <Badge variant={isError ? 'danger' : 'warning'} title={message} className="max-w-xs">
          {isError ? (
            <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          ) : (
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          )}
          <span className="truncate">{isError ? 'Service unavailable' : 'Service degraded'}</span>
        </Badge>
        <Button
          variant="ghost"
          size="sm"
          aria-label="Retry connection"
          title={`${message}. Retrying automatically.`}
          disabled={isFetching}
          onClick={() => {
            void refetch()
          }}
        >
          <RotateCcw className={`h-3.5 w-3.5 ${isFetching ? 'animate-spin' : ''}`} aria-hidden="true" />
        </Button>
      </div>
    )
  }

  if (!showHealthyStatus()) {
    return null
  }

  return (
    <Badge variant="success">
      <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      API ok
    </Badge>
  )
}
