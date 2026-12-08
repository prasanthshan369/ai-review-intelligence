import { Skeleton, SkeletonRegion, TableSkeleton } from '@/shared/ui/Skeleton'

/** Mirrors the results layout: 5 KPI tiles, sentiment + attribute charts, review table. */
export function ResultsSkeleton() {
  return (
    <SkeletonRegion label="Loading analysis results" className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {Array.from({ length: 5 }).map((_, idx) => (
          <div key={idx} className="space-y-3 rounded-xl border border-border bg-surface p-4">
            <Skeleton className="h-3 w-24" />
            <Skeleton className="h-7 w-16" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-4 rounded-xl border border-border bg-surface p-6 lg:col-span-5">
          <Skeleton className="h-4 w-36" />
          <Skeleton className="mx-auto h-40 w-40 rounded-full" />
        </div>
        <div className="space-y-4 rounded-xl border border-border bg-surface p-6 lg:col-span-7">
          <Skeleton className="h-4 w-48" />
          {['w-4/5', 'w-3/4', 'w-2/3', 'w-1/2'].map((width) => (
            <Skeleton key={width} className={`h-5 ${width}`} />
          ))}
        </div>
      </div>
      <TableSkeleton rows={6} columns={6} />
    </SkeletonRegion>
  )
}
