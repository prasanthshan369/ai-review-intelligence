import { CornerDownRight } from 'lucide-react'
import { buildCategoryGroups } from '@/features/brands/attributeTree'
import type { ApiError } from '@/shared/api/errors'
import type { BrandAttributeItem } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Card } from '@/shared/ui/Card'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { ScrollArea } from '@/shared/ui/ScrollArea'

interface AttributeListProps {
  brandName: string
  items: readonly BrandAttributeItem[] | undefined
  isPending: boolean
  isError: boolean
  error: ApiError | null
}

function AttributeListSkeleton() {
  return (
    <div
      className="grid h-full grid-cols-1 gap-4 lg:grid-rows-2"
      aria-label="Loading brand attributes"
    >
      {Array.from({ length: 2 }).map((_, idx) => (
        <Card key={idx} className="animate-pulse space-y-3">
          <div className="h-4 w-40 rounded bg-surface-muted" />
          <div className="h-8 w-full rounded bg-surface-muted" />
          <div className="h-8 w-5/6 rounded bg-surface-muted" />
        </Card>
      ))}
    </div>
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
      <Card className="flex h-full min-h-48 items-center justify-center text-center">
        <p className="max-w-xs text-sm text-muted">
          Enter a brand name above to view default and custom attributes.
        </p>
      </Card>
    )
  }

  if (isPending) {
    return <AttributeListSkeleton />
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
