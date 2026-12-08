import { formatDateTime } from '@/features/approvals/responseSelectors'
import type { ResponseItem } from '@/shared/api/types'

export type GuidanceTone = 'info' | 'warning' | 'danger' | 'success'

export interface Guidance {
  tone: GuidanceTone
  text: string
}

function flaggedCategories(item: ResponseItem): string {
  const categories = [...new Set((item.guardrail_findings ?? []).map((f) => f.category))]
  return categories.join(', ')
}

/** One plain-language next step for the reviewer, based only on the item's current state. */
export function nextStep(item: ResponseItem): Guidance {
  if (item.status === 'Failed' || !item.reply) {
    return {
      tone: 'danger',
      text: `No reply was generated: ${item.error_details ?? 'unknown error'}. Run "Generate replies" again for this analysis.`,
    }
  }
  if (item.publishing_status === 'Published') {
    return {
      tone: 'success',
      text: `Published (Mock) on ${formatDateTime(item.published_at)}. No action needed.`,
    }
  }
  if (item.approval_status === 'Rejected') {
    const reason = item.rejection_reason ? `: ${item.rejection_reason}` : ''
    return { tone: 'info', text: `Rejected${reason}. No action needed.` }
  }
  if (item.approval_status === 'Approved') {
    return item.publishing_status === 'Failed'
      ? {
          tone: 'danger',
          text: `Mock publish failed: ${item.error_details ?? 'unknown error'}. Fix the cause, then Retry publish.`,
        }
      : { tone: 'info', text: 'Approved. Use Publish (Mock) to record it as published.' }
  }
  if (item.guardrail_status === 'Flagged') {
    return {
      tone: 'warning',
      text: `Flagged (${flaggedCategories(item)}). Check that the reply does not promise refunds, argue or share personal details. Approve if it is safe, otherwise Edit & approve or Reject.`,
    }
  }
  if (item.low_uniqueness) {
    return {
      tone: 'warning',
      text: 'Too similar to an earlier reply of this brand. Edit it to be more specific, or approve if it is acceptable.',
    }
  }
  if (item.approval_required) {
    const reason = item.manual_review_reasons?.[0] ?? 'needs a human check'
    return { tone: 'info', text: `Needs your approval (${reason}). Approve, edit or reject.` }
  }
  return { tone: 'info', text: 'Routine reply. Approve it, or edit it first if you want to change the wording.' }
}

/** Plain explanation of the uniqueness score shown next to the number. */
export function uniquenessExplanation(item: ResponseItem): string | null {
  const uniqueness = item.uniqueness
  if (!uniqueness) return null
  return `1.00 means completely different from this brand's earlier replies. A draft is rewritten when its similarity to an earlier reply is above ${uniqueness.threshold.toFixed(2)} (uniqueness below ${(1 - uniqueness.threshold).toFixed(2)}).`
}
