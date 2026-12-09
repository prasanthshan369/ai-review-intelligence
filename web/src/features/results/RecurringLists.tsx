import { ThumbsDown, ThumbsUp, type LucideIcon } from 'lucide-react'
import { filterRecurringByBusiness } from '@/features/results/selectors'
import type { AttributeImportance } from '@/shared/api/types'
import { Badge, type BadgeVariant } from '@/shared/ui/Badge'
import { Card } from '@/shared/ui/Card'

interface RecurringListsProps {
  recurringNegative: readonly AttributeImportance[]
  recurringPositive: readonly AttributeImportance[]
  selectedBusiness?: string
}

interface RecurringCardProps {
  title: string
  subtitle: string
  emptyText: string
  items: readonly AttributeImportance[]
  variant: BadgeVariant
  Icon: LucideIcon
  countField: 'negative_count' | 'positive_count'
  countLabel: string
}

function RecurringCard({
  title,
  subtitle,
  emptyText,
  items,
  variant,
  Icon,
  countField,
  countLabel,
}: RecurringCardProps) {
  return (
    <Card className="h-full">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold tracking-tight text-text">
            <Icon className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
            {title}
          </h2>
          <p className="mt-0.5 text-xs text-muted">{subtitle}</p>
        </div>
        <Badge variant={variant}>{items.length}</Badge>
      </div>

      {items.length === 0 ? (
        <p className="mt-4 text-sm text-muted">{emptyText}</p>
      ) : (
        <ul className="mt-4 divide-y divide-border">
          {items.map((item) => (
            <li
              key={`${item.business_name}::${item.attribute_id}`}
              className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm"
            >
              <div className="min-w-0">
                <div className="font-medium text-text">{item.attribute}</div>
                <div className="text-xs text-muted">{item.business_name}</div>
              </div>
              <Badge variant={variant}>
                {item[countField]} {countLabel} · {item.mention_count} total
              </Badge>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

export function RecurringLists({
  recurringNegative,
  recurringPositive,
  selectedBusiness,
}: RecurringListsProps) {
  const issues = filterRecurringByBusiness(recurringNegative, selectedBusiness)
  const strengths = filterRecurringByBusiness(recurringPositive, selectedBusiness)

  return (
    <section aria-label="Recurring themes" className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <RecurringCard
        title="Recurring issues"
        subtitle="Attributes with repeated negative feedback"
        emptyText="No recurring issues detected for this selection."
        items={issues}
        variant="negative"
        Icon={ThumbsDown}
        countField="negative_count"
        countLabel="negative"
      />
      <RecurringCard
        title="Recurring strengths"
        subtitle="Attributes with repeated positive feedback"
        emptyText="No recurring strengths detected for this selection."
        items={strengths}
        variant="positive"
        Icon={ThumbsUp}
        countField="positive_count"
        countLabel="positive"
      />
    </section>
  )
}
