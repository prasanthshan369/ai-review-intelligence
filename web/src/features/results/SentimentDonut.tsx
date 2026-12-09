import { Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { sentimentCounts } from '@/features/results/selectors'
import { SENTIMENT_META } from '@/features/results/sentimentMeta'
import { useChartColors } from '@/features/results/useChartColors'
import type { Agent3Output, Sentiment } from '@/shared/api/types'
import { Badge, type BadgeVariant } from '@/shared/ui/Badge'
import { Card } from '@/shared/ui/Card'

interface SentimentDonutProps {
  results: readonly Agent3Output[]
}

interface SentimentSlice {
  name: Sentiment
  count: number
  percent: number
  fill: string
  badgeVariant: BadgeVariant
  textClass: string
}

interface TooltipEntryPayload {
  payload?: SentimentSlice
}

function SentimentTooltip({
  active,
  payload,
}: {
  active?: boolean
  payload?: readonly TooltipEntryPayload[]
}) {
  const item = payload?.[0]?.payload
  if (!active || !item) {
    return null
  }
  return (
    <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs text-text shadow-md">
      <div className="font-semibold">{item.name}</div>
      <div className="mt-0.5 text-muted">
        {item.count} {item.count === 1 ? 'review' : 'reviews'} ({item.percent.toFixed(1)}%)
      </div>
    </div>
  )
}

export function SentimentDonut({ results }: SentimentDonutProps) {
  const colors = useChartColors()
  const counts = sentimentCounts(results)

  const slices: SentimentSlice[] = SENTIMENT_META.map(({ name, colorKey, badgeVariant, textClass }) => {
    const count = counts[name]
    return {
      name,
      count,
      percent: counts.succeeded > 0 ? (count / counts.succeeded) * 100 : 0,
      fill: colors[colorKey],
      badgeVariant,
      textClass,
    }
  })

  const chartSlices = slices.filter((item) => item.count > 0)

  return (
    <Card className="flex h-full flex-col">
      <div>
        <h2 className="text-base font-semibold tracking-tight text-text">Review Sentiment</h2>
        <p className="mt-0.5 text-xs text-muted">
          Overall sentiment distribution across successful reviews
        </p>
      </div>

      {counts.succeeded === 0 ? (
        <div className="flex flex-1 items-center justify-center py-14 text-sm text-muted">
          No successful reviews available to chart.
        </div>
      ) : (
        <div className="mt-4 flex flex-1 flex-col justify-between gap-5">
          <div className="relative h-60 w-full lg:h-auto lg:min-h-60 lg:flex-1">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={chartSlices}
                  dataKey="count"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius="64%"
                  outerRadius="92%"
                  paddingAngle={chartSlices.length > 1 ? 2 : 0}
                  stroke="none"
                />
                <Tooltip content={<SentimentTooltip />} />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
              <span className="text-3xl font-semibold tracking-tight text-text">
                {counts.succeeded}
              </span>
              <span className="text-xs text-muted">succeeded</span>
            </div>
          </div>

          <ul className="grid grid-cols-1 gap-2.5 sm:grid-cols-2" aria-label="Sentiment breakdown">
            {slices.map((item) => (
              <li
                key={item.name}
                className="flex items-center justify-between gap-2 rounded-lg border border-border bg-surface-muted px-3 py-2 text-xs"
              >
                <Badge variant={item.badgeVariant} className="px-2 py-0.5">
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: item.fill }}
                    aria-hidden="true"
                  />
                  {item.name}
                </Badge>
                <span className={`font-mono font-semibold ${item.textClass}`}>
                  {item.count} ({item.percent.toFixed(0)}%)
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  )
}
