import type { ReactNode } from 'react'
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

function AttributeListCard({ children }: { children: ReactNode }) {
  return (
    <Card className="flex flex-col lg:h-full lg:min-h-0">
      <h2 className="text-base font-semibold tracking-tight text-text">Brand Attributes</h2>
      <p className="mt-1 text-xs text-muted">
        Default attributes by business category, plus this brand&apos;s custom ones.
      </p>
      <div className="mt-4 flex min-h-0 flex-1 flex-col">{children}</div>
    </Card>
  )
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
      <AttributeListCard>
        <div className="flex flex-1 flex-col items-center justify-center gap-2.5 py-8 text-center">
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-brand/10 text-brand">
            <Tags className="h-5 w-5" aria-hidden="true" />
          </span>
          <p className="text-xs leading-relaxed text-muted">
            Select or add a brand above to view default and custom attributes.
          </p>
        </div>
      </AttributeListCard>
    )
  }

  if (isPending) {
    return (
      <AttributeListCard>
        <SkeletonRegion
          label="Loading brand attributes"
          className="min-h-48 flex-1 overflow-hidden rounded-lg border border-border"
        >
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
      </AttributeListCard>
    )
  }

  if (isError && error) {
    return (
      <AttributeListCard>
        <ErrorMessage error={error} title="Unable to load brand attributes" />
      </AttributeListCard>
    )
  }

  const groups = buildCategoryGroups(items ?? [])

  if (groups.length === 0) {
    return (
      <AttributeListCard>
        <p className="py-8 text-center text-sm text-muted">
          No attributes found for this brand or category.
        </p>
      </AttributeListCard>
    )
  }

  return (
    <AttributeListCard>
      <ScrollArea
        aria-label="Brand attributes"
        className="max-h-[36rem] rounded-lg lg:max-h-none lg:min-h-0 lg:flex-1"
      >
        <div className="divide-y divide-border">
          {groups.map((group) => (
            <section key={group.category} aria-label={group.category}>
              <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-border bg-surface px-4 py-3">
                <h3 className="text-sm font-semibold text-text">{group.category}</h3>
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
    </AttributeListCard>
  )
}
