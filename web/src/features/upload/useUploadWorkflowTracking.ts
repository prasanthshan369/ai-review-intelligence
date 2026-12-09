import { useQuery } from '@tanstack/react-query'
import { useJobStatus } from '@/features/jobs/useJobStatus'
import { useResponseJobStatus } from '@/features/jobs/useResponseJobStatus'
import { responseKeys } from '@/shared/api/queryKeys'
import { getResponseUploadStatus } from '@/shared/api/responses'

const POLL_INTERVAL_MS = 2_000

/**
 * Polls an accepted upload and, while it runs, the Agent 3 analysis job or the Agent 4 reply
 * job behind it, returning progress for each step.
 */
export function useUploadWorkflowTracking(trackingUploadId: string | null) {
  const statusQuery = useQuery({
    queryKey: responseKeys.upload(trackingUploadId ?? ''),
    queryFn: () => getResponseUploadStatus(trackingUploadId ?? ''),
    enabled: Boolean(trackingUploadId),
    refetchInterval: (query) => {
      if (query.state.status === 'error') return false
      const st = query.state.data?.status
      return st === 'ready' || st === 'analyzing' || st === 'generating'
        ? POLL_INTERVAL_MS
        : false
    },
  })

  const trackedStatus = statusQuery.data
  const analyzingJobQuery = useJobStatus(
    trackedStatus?.status === 'analyzing'
      ? (trackedStatus.review_intelligence_job_id ?? null)
      : null,
  )
  const analyzingJob = analyzingJobQuery.data
  const analyzedCount = analyzingJob ? analyzingJob.succeeded + analyzingJob.failed : 0
  const analyzingTotal = analyzingJob?.total ?? 0
  const analyzingPercent =
    analyzingTotal > 0 ? Math.min(100, Math.round((analyzedCount / analyzingTotal) * 100)) : 0

  const responseJobQuery = useResponseJobStatus(
    trackedStatus?.status === 'generating' ? (trackedStatus.response_job_id ?? null) : null,
  )
  const responseJob = responseJobQuery.data
  const generatedCount = responseJob ? responseJob.succeeded + responseJob.failed : 0
  const responseTotal = responseJob?.total ?? 0
  const responsePercent =
    responseTotal > 0 ? Math.min(100, Math.round((generatedCount / responseTotal) * 100)) : 0

  const isAgent3Completed =
    trackedStatus?.status === 'generating' ||
    trackedStatus?.status === 'completed' ||
    analyzingJob?.status === 'completed'


  return {
    statusQuery,
    trackedStatus,
    analyzingJob,
    analyzedCount,
    analyzingPercent,
    responseJob,
    generatedCount,
    responsePercent,
    isAgent3Completed,
  }
}
