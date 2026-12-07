import { AlertCircle, AlertTriangle, CheckCircle2, Loader2 } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { getHealth } from '@/shared/api/health'
import { Badge } from '@/shared/ui/Badge'

export function HealthBadge() {
  const { data, error, isError, isPending } = useQuery({
    queryKey: ['health'],
    queryFn: getHealth,
    refetchInterval: 30_000,
  })

  if (isPending) {
    return (
      <Badge variant="neutral">
        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
        Checking API…
      </Badge>
    )
  }

  if (isError) {
    return (
      <Badge variant="danger" title={error.message} className="max-w-xs">
        <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span className="truncate">{error.message}</span>
      </Badge>
    )
  }

  if (data.database === 'error') {
    return (
      <Badge variant="warning" title="Backend reachable, PostgreSQL check failed">
        <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        DB error
      </Badge>
    )
  }

  return (
    <Badge variant="success">
      <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      API ok
    </Badge>
  )
}
