import {
  columnFilteringFeature,
  createColumnHelper,
  createFilteredRowModel,
  createPaginatedRowModel,
  createSortedRowModel,
  filterFn_equalsString,
  filterFn_includesString,
  globalFilteringFeature,
  rowPaginationFeature,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_basic,
  tableFeatures,
} from '@tanstack/react-table'
import type { ReviewRow } from '@/features/results/selectors'
import { SENTIMENT_BADGE_VARIANTS } from '@/features/results/sentimentMeta'
import { Badge } from '@/shared/ui/Badge'

export const reviewTableFeatures = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: {
    alphanumeric: sortFn_alphanumeric,
    basic: sortFn_basic,
  },
  columnFilteringFeature,
  globalFilteringFeature,
  filteredRowModel: createFilteredRowModel(),
  filterFns: {
    includesString: filterFn_includesString,
    equalsString: filterFn_equalsString,
  },
  rowPaginationFeature,
  paginatedRowModel: createPaginatedRowModel(),
})

const columnHelper = createColumnHelper<typeof reviewTableFeatures, ReviewRow>()

export const reviewTableColumns = columnHelper.columns([
  columnHelper.accessor('review_id', {
    header: 'Review ID',
    sortFn: 'alphanumeric',
    cell: (ctx) => <span className="font-mono text-sm font-medium text-text">{ctx.getValue()}</span>,
  }),
  columnHelper.accessor('business_name', {
    header: 'Business',
    sortFn: 'alphanumeric',
    cell: (ctx) => <span className="text-sm text-text">{ctx.getValue()}</span>,
  }),
  columnHelper.accessor('star_rating', {
    header: 'Stars',
    sortFn: 'basic',
    sortUndefined: 'last',
    cell: (ctx) => {
      const val = ctx.getValue()
      return <span className="font-mono text-sm text-text">{val !== null ? `${val} ★` : '—'}</span>
    },
  }),
  columnHelper.accessor('review_text', {
    header: 'Review',
    enableSorting: false,
    cell: (ctx) => {
      const text = ctx.getValue()
      return (
        <p className="line-clamp-2 max-w-md text-sm text-muted">
          {text || 'Review text unavailable'}
        </p>
      )
    },
  }),
  columnHelper.accessor('sentiment', {
    header: 'Sentiment',
    filterFn: 'equalsString',
    sortFn: 'alphanumeric',
    sortUndefined: 'last',
    cell: (ctx) => {
      const sentiment = ctx.getValue()
      if (!sentiment) {
        return <span className="text-sm text-muted">—</span>
      }
      return <Badge variant={SENTIMENT_BADGE_VARIANTS[sentiment]}>{sentiment}</Badge>
    },
  }),
  columnHelper.accessor('confidence', {
    header: 'Confidence %',
    sortFn: 'basic',
    sortUndefined: 'last',
    cell: (ctx) => {
      const val = ctx.getValue()
      return (
        <span className="font-mono text-sm text-text">
          {val !== null ? `${Math.round(val * 100)}%` : '—'}
        </span>
      )
    },
  }),
  columnHelper.accessor('attributeCount', {
    header: 'Attributes',
    sortFn: 'basic',
    cell: (ctx) => <span className="font-mono text-sm text-text">{ctx.getValue()}</span>,
  }),
  columnHelper.accessor('status', {
    header: 'Status',
    filterFn: 'equalsString',
    sortFn: 'alphanumeric',
    cell: (ctx) => {
      const status = ctx.getValue()
      return <Badge variant={status === 'Success' ? 'success' : 'danger'}>{status}</Badge>
    },
  }),
])

export const GLOBAL_FILTER_COLUMN_IDS = new Set([
  'review_id',
  'business_name',
  'review_text',
  'sentiment',
  'status',
])
