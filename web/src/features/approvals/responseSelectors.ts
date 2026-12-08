import type {
  ApprovalStatus,
  GuardrailStatus,
  PublishingStatus,
  ResponseItem,
} from '@/shared/api/types'
import type { BadgeVariant } from '@/shared/ui/Badge'

export const QUEUE_FILTERS = ['All', 'Pending', 'Flagged', 'Approved', 'Rejected'] as const
export type QueueFilter = (typeof QUEUE_FILTERS)[number]

export interface ResponseCounts {
  total: number
  pending: number
  flagged: number
  approved: number
  rejected: number
  published: number
  publishFailed: number
  generationFailed: number
}

export function isFlagged(item: ResponseItem): boolean {
  return item.guardrail_status === 'Flagged'
}

export function computeResponseCounts(items: readonly ResponseItem[]): ResponseCounts {
  const counts: ResponseCounts = {
    total: items.length,
    pending: 0,
    flagged: 0,
    approved: 0,
    rejected: 0,
    published: 0,
    publishFailed: 0,
    generationFailed: 0,
  }
  for (const item of items) {
    if (item.status === 'Failed') {
      counts.generationFailed += 1
      continue
    }
    if (item.approval_status === 'Pending') counts.pending += 1
    if (item.approval_status === 'Approved') counts.approved += 1
    if (item.approval_status === 'Rejected') counts.rejected += 1
    if (isFlagged(item)) counts.flagged += 1
    if (item.publishing_status === 'Published') counts.published += 1
    if (item.publishing_status === 'Failed') counts.publishFailed += 1
  }
  return counts
}

/** Queue filter: Pending/Approved/Rejected by approval status, Flagged by guardrail status. */
export function filterResponses(
  items: readonly ResponseItem[],
  filter: QueueFilter,
): ResponseItem[] {
  switch (filter) {
    case 'All':
      return [...items]
    case 'Flagged':
      return items.filter(isFlagged)
    default:
      // Generation failures have no reply to act on, so they only appear under "All".
      return items.filter((item) => item.status === 'Success' && item.approval_status === filter)
  }
}

export const APPROVAL_BADGE: Record<ApprovalStatus, BadgeVariant> = {
  Pending: 'warning',
  Approved: 'success',
  Rejected: 'danger',
}

export const GUARDRAIL_BADGE: Record<GuardrailStatus, BadgeVariant> = {
  Passed: 'success',
  Flagged: 'danger',
}

export const PUBLISHING_BADGE: Record<PublishingStatus, BadgeVariant> = {
  Pending: 'neutral',
  Published: 'success',
  Failed: 'danger',
}

export function formatUniqueness(item: ResponseItem): string {
  const score = item.uniqueness?.uniqueness_score
  return typeof score === 'number' ? score.toFixed(2) : '—'
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  // e.g. "8 Dec 2026, 10:50" in the viewer's locale and time zone; seconds add noise.
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString(undefined, {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
}

/** Replace one item in a cached list after an approval action. */
export function replaceResponse(
  items: readonly ResponseItem[] | undefined,
  updated: ResponseItem,
): ResponseItem[] | undefined {
  return items?.map((item) => (item.id === updated.id ? updated : item))
}

export const HISTORY_FILTERS = ['All', 'Published', 'Failed'] as const
export type HistoryFilter = (typeof HISTORY_FILTERS)[number]

/** Only one publisher exists today; the backend stores no publisher type column. */
export const PUBLISHER_LABEL = 'Mock GBP'

export const MOCK_PUBLISH_NOTICE =
  'Demo Mode: Responses are recorded by the Mock GBP Publisher. They are NOT published to a real Google Business Profile.'

/** Rows with a real publish attempt (Published or Failed), newest publish first.
 * Failed attempts have no published_at, so they follow the dated rows. */
export function filterPublishingHistory(
  items: readonly ResponseItem[],
  filter: HistoryFilter,
): ResponseItem[] {
  const attempted = items.filter(
    (item) =>
      item.status === 'Success' &&
      (item.publishing_status === 'Published' || item.publishing_status === 'Failed'),
  )
  const filtered =
    filter === 'All' ? attempted : attempted.filter((item) => item.publishing_status === filter)
  return [...filtered].sort((a, b) => (b.published_at ?? '').localeCompare(a.published_at ?? ''))
}

/** Why a pending reply needs a closer look than routine ones; null when routine. */
export function attentionReason(item: ResponseItem): string | null {
  if (item.status !== 'Success' || item.approval_status !== 'Pending') return null
  if (isFlagged(item)) return 'guardrail flagged'
  if (item.low_uniqueness) return 'too similar to earlier replies'
  return null
}
