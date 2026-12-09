import type { ResponseItem } from '@/shared/api/types'

/** Client-side mirror of the backend state machine, used only to enable buttons.
 * The backend stays the authority and answers 409 for anything not allowed. */
export interface AllowedActions {
  approve: boolean
  edit: boolean
  reject: boolean
  publish: boolean
}

export function allowedActions(item: ResponseItem): AllowedActions {
  const hasReply = item.status === 'Success' && Boolean(item.reply)
  const published = item.publishing_status === 'Published'
  const pending = item.approval_status === 'Pending'
  const approved = item.approval_status === 'Approved'
  return {
    approve: hasReply && pending,
    edit: hasReply && !published && (pending || approved),
    reject: hasReply && !published && (pending || approved),
    publish: hasReply && approved && !published,
  }
}

/** Explicit regeneration is allowed only for current non-Approved, non-Published responses. */
export function canRegenerate(item: ResponseItem): boolean {
  return (
    (item.is_current ?? true) &&
    item.publishing_status !== 'Published' &&
    item.approval_status !== 'Approved'
  )
}

/** Why Publish is disabled, shown under the action buttons; null when it is enabled. */
export function publishBlockedReason(item: ResponseItem): string | null {
  if (allowedActions(item).publish) return null
  if (item.status !== 'Success' || !item.reply) return 'There is no reply to publish.'
  if (item.publishing_status === 'Published') return 'Already published (Mock).'
  if (item.approval_status === 'Rejected') return 'Rejected replies are not published.'
  return 'Publish becomes available after you approve the reply.'
}
