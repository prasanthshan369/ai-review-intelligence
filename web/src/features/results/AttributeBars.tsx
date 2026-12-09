import { useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { businessNames, topAttributes } from '@/features/results/selectors'
import { useChartColors } from '@/features/results/useChartColors'
import type { AttributeImportance } from '@/shared/api/types'
import { Card } from '@/shared/ui/Card'

interface AttributeBarsProps {
  attributeImportance: readonly AttributeImportance[]
  selectedBusiness?: string
  onSelectBusiness?: (business: string) => void
}

interface AttributeBarRow extends AttributeImportance {
  label: string
}

interface AttributeTooltipPayload {
  payload?: AttributeBarRow
}

function AttributeTooltip({
  active,
  payload,
}: {
  active?: boolean
  payload?: readonly AttributeTooltipPayload[]
}) {
  const row = payload?.[0]?.payload
  if (!active || !row) {
    return null
  }
  return (
    <div className="rounded-lg border border-border bg-surface p-3 text-xs text-text shadow-md">
      <div className="font-semibold">{row.attribute}</div>
      <div className="text-muted">{row.business_name}</div>
      <div className="mt-2 flex items-center justify-between gap-4 border-t border-border pt-2">
        <span className="text-muted">Importance</span>
        <span className="font-mono font-semibold">{(row.importance * 100).toFixed(1)}%</span>
      </div>
      <div className="mt-1 flex items-center justify-between gap-4">
        <span className="text-muted">Mentions</span>
        <span className="font-mono font-semibold">{row.mention_count}</span>
      </div>
      <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-0.5 border-t border-border pt-2">
        <span className="text-positive">Positive: {row.positive_count}</span>
        <span className="text-negative">Negative: {row.negative_count}</span>
        <span className="text-neutral">Neutral: {row.neutral_count}</span>
        <span className="text-mixed">Mixed: {row.mixed_count}</span>
      </div>
    </div>
  )
}

const SENTIMENT_SERIES = [
  { dataKey: 'positive_count', label: 'Positive', colorKey: 'positive' },
  { dataKey: 'negative_count', label: 'Negative', colorKey: 'negative' },
  { dataKey: 'neutral_count', label: 'Neutral', colorKey: 'neutral' },
  { dataKey: 'mixed_count', label: 'Mixed', colorKey: 'mixed' },
] as const

export function AttributeBars({
  attributeImportance,
  selectedBusiness,
  onSelectBusiness,
}: AttributeBarsProps) {
  const colors = useChartColors()
  const [internalBusiness, setInternalBusiness] = useState('')
  const rawBusiness = selectedBusiness ?? internalBusiness
  const setBusiness = onSelectBusiness ?? setInternalBusiness

  const businesses = businessNames(attributeImportance)
  const activeBusiness = businesses.includes(rawBusiness) ? rawBusiness : ''
  const topRows = topAttributes(attributeImportance, activeBusiness || undefined, 10)
  const showBusinessInLabel = businesses.length > 1 && !activeBusiness

  const chartRows: AttributeBarRow[] = topRows.map((item) => ({
    ...item,
    label: showBusinessInLabel ? `${item.attribute} (${item.business_name})` : item.attribute,
  }))

  const chartHeight = Math.max(240, chartRows.length * 36 + 40)

  return (
    <Card className="flex h-full flex-col">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold tracking-tight text-text">
            Top Attributes by Importance
          </h2>
          <p className="mt-0.5 text-xs text-muted">
            Top 10 mentioned attributes stacked by sentiment
          </p>
        </div>

        {businesses.length > 1 ? (
          <div>
            <label htmlFor="attribute-business-filter" className="sr-only">
              Filter by business
            </label>
            <select
              id="attribute-business-filter"
              value={activeBusiness}
              onChange={(event) => setBusiness(event.target.value)}
              className="rounded-lg border border-border bg-surface px-3 py-1.5 text-xs font-medium text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
            >
              <option value="">All businesses</option>
              {businesses.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </div>
        ) : null}
      </div>

      {chartRows.length === 0 ? (
        <div className="flex flex-1 items-center justify-center py-14 text-sm text-muted">
          No attribute mentions recorded for this selection.
        </div>
      ) : (
        <div className="mt-4 flex flex-1 flex-col justify-between gap-4">
          <div style={{ height: chartHeight }} className="w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={chartRows}
                layout="vertical"
                margin={{ top: 4, right: 16, left: 4, bottom: 4 }}
              >
                <CartesianGrid
                  stroke={colors.border}
                  strokeDasharray="3 3"
                  horizontal={false}
                />
                <XAxis
                  type="number"
                  allowDecimals={false}
                  stroke={colors.textMuted}
                  tick={{ fill: colors.textMuted, fontSize: 12 }}
                />
                <YAxis
                  type="category"
                  dataKey="label"
                  width={150}
                  stroke={colors.textMuted}
                  tick={{ fill: colors.textMuted, fontSize: 12 }}
                />
                <Tooltip
                  content={<AttributeTooltip />}
                  cursor={{ fill: colors.border, opacity: 0.2 }}
                />
                {SENTIMENT_SERIES.map((series) => (
                  <Bar
                    key={series.dataKey}
                    dataKey={series.dataKey}
                    name={series.label}
                    stackId="sentiment"
                    fill={colors[series.colorKey]}
                  />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="flex flex-wrap items-center gap-4 text-xs text-muted">
            {SENTIMENT_SERIES.map((series) => (
              <span key={series.dataKey} className="inline-flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-xs"
                  style={{ backgroundColor: colors[series.colorKey] }}
                  aria-hidden="true"
                />
                <span>{series.label}</span>
              </span>
            ))}
          </div>
        </div>
      )}
    </Card>
  )
}
