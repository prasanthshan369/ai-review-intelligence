import { useQuery } from '@tanstack/react-query'
import { responseKeys } from '@/shared/api/queryKeys'
import { getResponseJob } from '@/shared/api/responses'

const RESPONSE_JOB_POLL_INTERVAL_MS = 2_000

/** Polls an active Agent 4 response job every 2s until it completes, fails, or errors. */
export function useResponseJobStatus(jobId: string | null) {
  const trimmedId = jobId?.trim() ?? ''

  return useQuery({
    queryKey: responseKeys.job(trimmedId),
    queryFn: () => getResponseJob(trimmedId),
    enabled: trimmedId.length > 0,
    refetchInterval: (query) => {
      if (query.state.status === 'error') {
        return false
      }
      const status = query.state.data?.status
      if (status === 'pending' || status === 'running') {
        return RESPONSE_JOB_POLL_INTERVAL_MS
      }
      return false
    },
  })
}

