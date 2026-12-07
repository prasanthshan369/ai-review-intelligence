import { useQuery } from '@tanstack/react-query'
import { getJobResults } from '@/shared/api/reviewIntelligence'
import { reviewIntelligenceKeys } from '@/shared/api/queryKeys'

export function useJobResults(jobId: string | null | undefined, isCompleted: boolean) {
  const trimmedId = jobId?.trim() ?? ''

  return useQuery({
    queryKey: reviewIntelligenceKeys.results(trimmedId),
    queryFn: () => getJobResults(trimmedId),
    enabled: trimmedId.length > 0 && isCompleted,
  })
}
