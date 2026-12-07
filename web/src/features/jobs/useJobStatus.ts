import { useQuery } from '@tanstack/react-query'
import { getJob } from '@/shared/api/reviewIntelligence'
import { reviewIntelligenceKeys } from '@/shared/api/queryKeys'

const JOB_POLL_INTERVAL_MS = 2_000

export function useJobStatus(jobId: string | null) {
  const trimmedId = jobId?.trim() ?? ''

  return useQuery({
    queryKey: reviewIntelligenceKeys.job(trimmedId),
    queryFn: () => getJob(trimmedId),
    enabled: trimmedId.length > 0,
    refetchInterval: (query) => {
      if (query.state.status === 'error') {
        return false
      }
      const status = query.state.data?.status
      if (status === 'pending' || status === 'running') {
        return JOB_POLL_INTERVAL_MS
      }
      return false
    },
  })
}
