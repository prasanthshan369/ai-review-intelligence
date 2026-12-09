import { CornerDownRight, Tags } from 'lucide-react'
import { buildCategoryGroups } from '@/features/brands/attributeTree'
import type { ApiError } from '@/shared/api/errors'
import type { BrandAttributeItem } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Card } from '@/shared/ui/Card'
import { Skeleton, SkeletonRegion } from '@/shared/ui/Skeleton'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { ScrollArea } from '@/shared/ui/ScrollArea'

interface AttributeListProps {
  brandName: string
  items: readonly BrandAttributeItem[] | undefined
  isPending: boolean
  isError: boolean
  error: ApiError | null
}

export function AttributeList({
  brandName,
  items,
  isPending,
  isError,
  error,
}: AttributeListProps) {
  if (!brandName.trim()) {
    return (
      <Card className="flex h-full min-h-64 items-center justify-center text-center">
        <div className="flex max-w-sm flex-col items-center gap-2.5">
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-brand/10 text-brand">
            <Tags className="h-5 w-5" aria-hidden="true" />
          </span>
          <h2 className="text-sm font-semibold text-text">No brand selected</h2>
          <p className="text-xs leading-relaxed text-muted">
            Enter a brand name above to view default and custom attributes.
          </p>
        </div>
      </Card>
    )
  }

  if (isPending) {
    return (
      <SkeletonRegion
        label="Loading brand attributes"
        className="h-full min-h-48 overflow-hidden rounded-xl border border-border bg-surface"
      >
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <Skeleton className="h-4 w-40" />
          <Skeleton className="h-5 w-8 rounded-full" />
        </div>
        {Array.from({ length: 8 }).map((_, idx) => (
          <div
            key={idx}
            className="flex items-center justify-between gap-4 border-b border-border px-4 py-3"
          >
            <Skeleton className="h-4 w-1/3" />
            <Skeleton className="h-3 w-24" />
          </div>
        ))}
      </SkeletonRegion>
    )
  }

  if (isError && error) {
    return (
      <Card className="flex h-full items-center justify-center">
        <div className="w-full">
          <ErrorMessage error={error} title="Unable to load brand attributes" />
        </div>
      </Card>
    )
  }

  const groups = buildCategoryGroups(items ?? [])

  if (groups.length === 0) {
    return (
      <Card className="flex h-full min-h-48 items-center justify-center text-center">
        <p className="max-w-xs text-sm text-muted">
          No attributes found for this brand or category.
        </p>
      </Card>
    )
  }

  return (
    <ScrollArea aria-label="Brand attributes" className="max-h-[36rem] lg:h-full lg:max-h-none">
      <div className="divide-y divide-border">
        {groups.map((group) => (
          <section key={group.category} aria-label={group.category}>
            <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-border bg-surface px-4 py-3">
              <h2 className="text-sm font-semibold text-text">{group.category}</h2>
              <Badge variant="neutral">{group.nodes.length}</Badge>
            </div>

            <ul className="divide-y divide-border bg-surface">
              {group.nodes.map(({ item, depth }) => (
                <li key={`${item.category}::${item.attribute_id}`} className="px-4 py-2">
                  <div
                    className="flex flex-wrap items-center justify-between gap-2"
                    style={{ paddingLeft: `${depth * 1.25}rem` }}
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      {depth > 0 ? (
                        <CornerDownRight
                          className="h-3.5 w-3.5 shrink-0 text-muted"
                          aria-hidden="true"
                        />
                      ) : null}
                      <span className="truncate text-sm font-medium text-text">{item.name}</span>
                    </div>

                    <div className="flex shrink-0 items-center gap-2">
                      {item.is_custom ? <Badge variant="info">Custom</Badge> : null}
                      <code className="font-mono text-xs text-muted">{item.attribute_id}</code>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </ScrollArea>
  )
}
