import { Skeleton, SkeletonRegion, TableSkeleton } from '@/shared/ui/Skeleton'

/** Mirrors the Replies & Approvals layout: KPI strip, tab band, filter pills, 6-row table. */
export function ResponsesSkeleton() {
  return (
    <SkeletonRegion label="Loading responses" className="space-y-6">
      <div className="grid grid-cols-2 gap-1.5 rounded-xl border border-border bg-surface p-1.5 sm:grid-cols-3 lg:grid-cols-5">
        {Array.from({ length: 5 }).map((_, idx) => (
          <div key={idx} className="space-y-2 p-4">
            <Skeleton className="h-3 w-24" />
            <Skeleton className="h-7 w-12" />
            <Skeleton className="h-3 w-28" />
          </div>
        ))}
      </div>
      <div className="space-y-4">
        <div className="flex gap-2">
          <Skeleton className="h-8 w-32" />
          <Skeleton className="h-8 w-36" />
        </div>
        <div className="flex gap-2">
          {Array.from({ length: 5 }).map((_, idx) => (
            <Skeleton key={idx} className="h-7 w-20 rounded-lg" />
          ))}
        </div>
        <TableSkeleton rows={6} columns={7} />
      </div>
    </SkeletonRegion>
  )
}
