import { useQuery } from '@tanstack/react-query'
import { getResponseJob, listResponses } from '@/shared/api/responses'
import { responseKeys } from '@/shared/api/queryKeys'

const JOB_POLL_INTERVAL_MS = 2_000

export function useResponseJob(jobId: string | null) {
  const trimmedId = jobId?.trim() ?? ''
  return useQuery({
    queryKey: responseKeys.job(trimmedId),
    queryFn: () => getResponseJob(trimmedId),
    enabled: trimmedId.length > 0,
    refetchInterval: (query) => {
      if (query.state.status === 'error') return false
      const status = query.state.data?.status
      return status === 'pending' || status === 'running' ? JOB_POLL_INTERVAL_MS : false
    },
  })
}

/** All responses (or one job's), capped at the backend page limit; filters run client-side. */
export function useResponses(jobId: string | null, enabled = true) {
  return useQuery({
    queryKey: responseKeys.list(jobId),
    queryFn: () => listResponses({ jobId }),
    enabled,
  })
}
