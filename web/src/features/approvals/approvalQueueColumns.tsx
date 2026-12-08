import {
  createColumnHelper,
  createPaginatedRowModel,
  createSortedRowModel,
  rowPaginationFeature,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_basic,
  tableFeatures,
} from '@tanstack/react-table'
import { AlertTriangle } from 'lucide-react'
import {
  APPROVAL_BADGE,
  attentionReason,
  formatUniqueness,
  GUARDRAIL_BADGE,
  PUBLISHING_BADGE,
} from '@/features/approvals/responseSelectors'
import { SENTIMENT_BADGE_VARIANTS } from '@/features/results/sentimentMeta'
import type { ResponseItem } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'

export const approvalQueueFeatures = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: { alphanumeric: sortFn_alphanumeric, basic: sortFn_basic },
  rowPaginationFeature,
  paginatedRowModel: createPaginatedRowModel(),
})

const columnHelper = createColumnHelper<typeof approvalQueueFeatures, ResponseItem>()

const dash = <span className="text-sm text-muted">—</span>

export const approvalQueueColumns = columnHelper.columns([
  columnHelper.accessor('review_id', {
    header: 'Review',
    sortFn: 'alphanumeric',
    cell: (ctx) => {
      const item = ctx.row.original
      const reason = attentionReason(item)
      return (
        <div className="min-w-36 space-y-0.5">
          <div className="flex items-center gap-1.5">
            {reason ? (
              <AlertTriangle
                className="h-4 w-4 shrink-0 text-danger"
                aria-label={`Needs attention: ${reason}`}
              />
            ) : null}
            <span className="font-mono text-sm font-medium text-text">{item.review_id}</span>
          </div>
          <p className="text-xs text-muted">{item.business_name}</p>
        </div>
      )
    },
  }),
  columnHelper.accessor((row) => row.review.review_text, {
    id: 'review_text',
    header: 'Customer review',
    enableSorting: false,
    cell: (ctx) => <p className="line-clamp-2 min-w-48 max-w-xs text-sm text-muted">{ctx.getValue()}</p>,
  }),
  columnHelper.accessor((row) => row.reply?.generated_response ?? row.error_details ?? '', {
    id: 'reply',
    header: 'Generated reply',
    enableSorting: false,
    cell: (ctx) => {
      const item = ctx.row.original
      return item.reply ? (
        <p className="line-clamp-2 min-w-56 max-w-sm text-sm text-text">
          {item.reply.generated_response}
        </p>
      ) : (
        <p className="line-clamp-2 min-w-56 max-w-sm text-sm text-danger">{item.error_details}</p>
      )
    },
  }),
  columnHelper.accessor((row) => row.review_sentiment ?? '', {
    id: 'sentiment',
    header: 'Sentiment',
    sortFn: 'alphanumeric',
    cell: (ctx) => {
      const sentiment = ctx.row.original.review_sentiment
      return sentiment ? (
        <Badge variant={SENTIMENT_BADGE_VARIANTS[sentiment]}>{sentiment}</Badge>
      ) : (
        dash
      )
    },
  }),
  columnHelper.accessor((row) => row.guardrail_status ?? '', {
    id: 'guardrail',
    header: 'Guardrail',
    sortFn: 'alphanumeric',
    cell: (ctx) => {
      const status = ctx.row.original.guardrail_status
      return status ? <Badge variant={GUARDRAIL_BADGE[status]}>{status}</Badge> : dash
    },
  }),
  columnHelper.accessor('approval_status', {
    header: 'Approval',
    sortFn: 'alphanumeric',
    cell: (ctx) =>
      ctx.row.original.status === 'Failed' ? (
        <Badge variant="danger" className="whitespace-nowrap">
          Generation failed
        </Badge>
      ) : (
        <Badge variant={APPROVAL_BADGE[ctx.getValue()]}>{ctx.getValue()}</Badge>
      ),
  }),
  columnHelper.accessor('publishing_status', {
    header: 'Publishing',
    sortFn: 'alphanumeric',
    cell: (ctx) => <Badge variant={PUBLISHING_BADGE[ctx.getValue()]}>{ctx.getValue()}</Badge>,
  }),
  columnHelper.accessor((row) => row.uniqueness?.uniqueness_score ?? -1, {
    id: 'uniqueness',
    header: 'Uniqueness',
    sortFn: 'basic',
    cell: (ctx) => (
      <span
        className="font-mono text-sm text-text"
        title="1.00 = completely different from earlier replies of this brand; lower = more similar"
      >
        {formatUniqueness(ctx.row.original)}
      </span>
    ),
  }),
])
