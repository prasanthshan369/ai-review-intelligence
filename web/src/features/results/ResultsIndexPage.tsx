import { useQuery } from '@tanstack/react-query'
import { BarChart3, Upload } from 'lucide-react'
import { Link, Navigate } from 'react-router'
import { getLastAnalysisJobId } from '@/features/jobs/lastJobStorage'
import { reviewIntelligenceKeys } from '@/shared/api/queryKeys'
import { getLatestCompletedJob } from '@/shared/api/reviewIntelligence'
import { Card } from '@/shared/ui/Card'
import { CenteredLoader } from '@/shared/ui/CenteredLoader'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'

/**
 * Landing route for /results: opens the job stored in this browser, otherwise the latest
 * completed analysis from the API (storage is per browser/origin and may be empty).
 */
export function ResultsIndexPage() {
  const lastJobId = getLastAnalysisJobId()
  const latestQuery = useQuery({
    queryKey: reviewIntelligenceKeys.latest,
    queryFn: getLatestCompletedJob,
    enabled: !lastJobId,
    retry: false,
  })

  const targetJobId = lastJobId ?? latestQuery.data?.job_id
  if (targetJobId) {
    return <Navigate to={`/results/${encodeURIComponent(targetJobId)}`} replace />
  }

  if (latestQuery.isPending) {
    return <CenteredLoader label="Opening latest analysis…" />
  }

  if (latestQuery.isError && latestQuery.error.status !== 404) {
    return <ErrorMessage title="Unable to load latest analysis" error={latestQuery.error} />
  }

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center py-8">
      <Card className="flex flex-col items-center gap-4 text-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-full bg-brand/10 text-brand">
          <BarChart3 className="h-6 w-6" aria-hidden="true" />
        </div>
        <div className="space-y-1">
          <h1 className="text-xl font-semibold tracking-tight text-text">
            No previous analysis found
          </h1>
          <p className="text-sm text-muted">
            Upload a raw review Excel or an Agent 3 output Excel to view sentiment and attribute
            results here.
          </p>
        </div>
        <Link
          to="/"
          className="inline-flex items-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-brand-foreground transition-colors hover:bg-brand-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
        >
          <Upload className="h-4 w-4" aria-hidden="true" />
          Upload &amp; Analyse
        </Link>
      </Card>
    </div>
  )
}

