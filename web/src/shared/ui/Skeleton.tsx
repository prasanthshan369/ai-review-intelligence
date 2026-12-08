import type { HTMLAttributes, ReactNode } from 'react'

/** One placeholder block; pulses only when the user allows motion. */
export function Skeleton({ className = '', ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      aria-hidden="true"
      className={['rounded-md bg-surface-muted motion-safe:animate-pulse', className]
        .filter(Boolean)
        .join(' ')}
      {...props}
    />
  )
}

interface SkeletonRegionProps {
  /** Screen-reader text, e.g. "Loading analysis results". */
  label: string
  className?: string
  children: ReactNode
}

/** Wraps a skeleton layout so assistive tech announces one busy region instead of blocks. */
export function SkeletonRegion({ label, className = '', children }: SkeletonRegionProps) {
  return (
    <div role="status" aria-busy="true" aria-label={label} className={className}>
      <span className="sr-only">{label}</span>
      {children}
    </div>
  )
}

/** Table-shaped placeholder: a header bar and `rows` evenly spaced row bars. */
export function TableSkeleton({ rows = 6, columns = 6 }: { rows?: number; columns?: number }) {
  return (
    <div className="overflow-hidden rounded-xl border border-border bg-surface">
      <div className="flex gap-4 border-b border-border px-4 py-3">
        {Array.from({ length: columns }).map((_, idx) => (
          <Skeleton key={idx} className="h-3 flex-1" />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, row) => (
        <div key={row} className="flex items-center gap-4 border-b border-border px-4 py-4 last:border-b-0">
          {Array.from({ length: columns }).map((__, col) => (
            <Skeleton key={col} className={col === 0 ? 'h-4 w-16 flex-none' : 'h-4 flex-1'} />
          ))}
        </div>
      ))}
    </div>
  )
}
