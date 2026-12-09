import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  Check,
  History,
  Loader2,
  Pencil,
  RefreshCw,
  Send,
  X,
  XCircle,
} from 'lucide-react'
import {
  allowedActions,
  canRegenerate,
  publishBlockedReason,
} from '@/features/approvals/actionRules'
import {
  nextStep,
  uniquenessExplanation,
  type GuidanceTone,
} from '@/features/approvals/guidance'
import {
  APPROVAL_BADGE,
  formatDateTime,
  formatUniqueness,
  GUARDRAIL_BADGE,
  PUBLISHING_BADGE,
} from '@/features/approvals/responseSelectors'
import { useResponseAction, type ResponseAction } from '@/features/approvals/useResponseAction'
import { SENTIMENT_BADGE_VARIANTS } from '@/features/results/sentimentMeta'
import { responseKeys } from '@/shared/api/queryKeys'
import { getResponseHistory } from '@/shared/api/responses'
import type { ResponseItem } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'

const MAX_REPLY_CHARS = 4096

interface ResponseDrawerProps {
  item: ResponseItem
  onClose: () => void
  onItemReplaced?: (updated: ResponseItem) => void
}

type Mode = 'view' | 'edit' | 'reject' | 'regenerate'

const GUIDANCE_CLASSES: Record<GuidanceTone, string> = {
  info: 'border-info/30 bg-info/10',
  warning: 'border-warning/30 bg-warning/10',
  danger: 'border-danger/30 bg-danger/10',
  success: 'border-success/30 bg-success/10',
}

function SectionTitle({ children }: { children: string }) {
  return (
    <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{children}</h3>
  )
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-mono text-sm text-text">{value}</dd>
    </div>
  )
}

export function ResponseDrawer({ item, onClose, onItemReplaced }: ResponseDrawerProps) {
  const closeButtonRef = useRef<HTMLButtonElement | null>(null)
  const [mode, setMode] = useState<Mode>('view')
  const [draft, setDraft] = useState(item.reply?.generated_response ?? '')
  const [reason, setReason] = useState('')
  const [lastAction, setLastAction] = useState<ResponseAction['type'] | null>(null)
  const [regenPreserved, setRegenPreserved] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const mutation = useResponseAction(item.id)
  const allowed = allowedActions(item)
  const allowRegenerate = canRegenerate(item)
  const guidance = nextStep(item)
  const publishHint = publishBlockedReason(item)
  const uniquenessHelp = uniquenessExplanation(item)
  const historyQuery = useQuery({
    queryKey: responseKeys.history(item.id),
    queryFn: () => getResponseHistory(item.id),
    enabled: historyOpen,
  })

  useEffect(() => {
    closeButtonRef.current?.focus()
  }, [item.id])

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onClose()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  function run(action: ResponseAction) {
    if (mutation.isPending) return
    setLastAction(action.type)
    setRegenPreserved(false)
    mutation.mutate(action, {
      onSuccess: (updated) => {
        setMode('view')
        setReason('')
        setDraft(updated.reply?.generated_response ?? '')
        if (action.type === 'regenerate') {
          if (updated.id === item.id) {
            setRegenPreserved(true)
          } else {
            onItemReplaced?.(updated)
          }
          return
        }
        if (action.type === 'reject') {
          onClose()
          return
        }
        if (action.type === 'publish' && updated.publishing_status === 'Published') {
          onClose()
        }
      },
    })
  }

  const draftTrimmed = draft.trim()
  const draftInvalid = draftTrimmed.length === 0 || draftTrimmed.length > MAX_REPLY_CHARS
  const busy = mutation.isPending
  const findings = item.guardrail_findings ?? []
  const reasons = item.manual_review_reasons ?? []

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-black/55 backdrop-blur-xs" aria-hidden="true" onClick={onClose} />

      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="response-drawer-title"
        className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-border bg-surface text-text shadow-xl"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-6 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="response-drawer-title" className="font-mono text-base font-semibold text-text">
                {item.review_id}
              </h2>
              {item.status === 'Failed' ? (
                <Badge variant="danger">Generation failed</Badge>
              ) : (
                <Badge variant={APPROVAL_BADGE[item.approval_status]}>{item.approval_status}</Badge>
              )}
              {item.guardrail_status ? (
                <Badge variant={GUARDRAIL_BADGE[item.guardrail_status]}>
                  Guardrail {item.guardrail_status}
                </Badge>
              ) : null}
              {item.edited ? <Badge variant="info">Edited</Badge> : null}
              {item.auto_approved ? <Badge variant="info">Auto-approved</Badge> : null}
              <Badge variant="neutral">v{item.version ?? 1}</Badge>
            </div>
            <p className="mt-1 text-xs text-muted">
              {item.business_name} · {item.review.star_rating} ★
              {item.review.reviewer_name ? ` · ${item.review.reviewer_name}` : ''}
            </p>
          </div>
          <Button
            ref={closeButtonRef}
            variant="ghost"
            size="sm"
            aria-label="Close response details"
            onClick={onClose}
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto p-6">
          <div
            role="status"
            aria-label="What to do"
            className={`rounded-xl border p-4 text-sm text-text ${GUIDANCE_CLASSES[guidance.tone]}`}
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-muted">What to do</p>
            <p className="mt-1">{guidance.text}</p>
          </div>

          <Card padding="sm" className="space-y-2 bg-surface-muted">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <SectionTitle>Customer review</SectionTitle>
              {item.review_sentiment ? (
                <Badge variant={SENTIMENT_BADGE_VARIANTS[item.review_sentiment]}>
                  {item.review_sentiment}
                </Badge>
              ) : null}
            </div>
            <p className="whitespace-pre-wrap text-sm leading-relaxed text-text">
              {item.review.review_text}
            </p>
          </Card>

          {findings.length > 0 ? (
            <section
              aria-label="Guardrail findings"
              className="space-y-2 rounded-xl border border-warning/30 bg-warning/10 p-4 text-sm"
            >
              <div className="flex items-center gap-2 font-semibold text-warning">
                <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Guardrail findings</span>
              </div>
              <ul className="list-disc space-y-1 pl-5 text-sm text-text">
                {findings.map((finding, idx) => (
                  <li key={idx}>
                    <span className="font-medium">{finding.category}</span> ({finding.source}):{' '}
                    {finding.reason}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {reasons.length > 0 ? (
            <section aria-label="Why approval is required" className="space-y-1 text-sm">
              <SectionTitle>Why approval is required</SectionTitle>
              <ul className="list-disc space-y-1 pl-5 text-text">
                {reasons.map((text, idx) => (
                  <li key={idx}>{text}</li>
                ))}
              </ul>
            </section>
          ) : null}

          <section className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <SectionTitle>Generated response</SectionTitle>
              {mode !== 'regenerate' ? (
                <button
                  type="button"
                  disabled={busy || !allowRegenerate || mode === 'edit'}
                  title={
                    !allowRegenerate
                      ? 'Approved and Published replies cannot be regenerated'
                      : 'Generate a new AI reply version'
                  }
                  onClick={() => setMode('regenerate')}
                  className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-info/50 bg-info/15 px-3 py-1.5 text-xs font-semibold text-info shadow-xs transition-colors hover:border-info/75 hover:bg-info/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-info focus-visible:ring-offset-2 focus-visible:ring-offset-surface disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  Regenerate
                </button>
              ) : null}
            </div>
            {mode === 'regenerate' ? (
              <div className="space-y-2 rounded-xl border border-border bg-surface-muted p-3">
                <p className="text-xs text-text">
                  Generate a new AI reply version? The current version (v{item.version ?? 1}) will
                  be preserved in version history.
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={busy}
                    onClick={() => run({ type: 'regenerate' })}
                  >
                    {busy && lastAction === 'regenerate' ? (
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <RefreshCw className="h-4 w-4" aria-hidden="true" />
                    )}
                    {busy && lastAction === 'regenerate' ? 'Regenerating…' : 'Confirm regenerate'}
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={busy}
                    onClick={() => setMode('view')}
                  >
                    Cancel
                  </Button>
                </div>
              </div>
            ) : null}
            {item.status === 'Failed' || !item.reply ? (
              <ErrorMessage
                title="No reply generated"
                error={{ message: item.error_details ?? 'Reply generation failed without details.' }}
              />
            ) : mode === 'edit' ? (
              <div className="space-y-2">
                <label htmlFor="reply-editor" className="text-xs font-medium text-text">
                  Edit reply (guardrails and uniqueness are re-checked; the reply returns to Pending)
                </label>
                <textarea
                  id="reply-editor"
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  rows={6}
                  className="w-full rounded-lg border border-border bg-surface p-3 text-sm text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
                />
                <p className="text-xs text-muted">
                  {draftTrimmed.length} / {MAX_REPLY_CHARS} characters
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button
                    disabled={busy || draftInvalid}
                    onClick={() => run({ type: 'edit', text: draftTrimmed })}
                  >
                    Save &amp; re-check
                  </Button>
                  <Button variant="secondary" disabled={busy} onClick={() => setMode('view')}>
                    Cancel
                  </Button>
                </div>
              </div>
            ) : (
              <Card padding="sm">
                <p className="whitespace-pre-wrap text-sm leading-relaxed text-text">
                  {item.reply.generated_response}
                </p>
              </Card>
            )}
            {item.reply ? (
              <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                <Detail label="Uniqueness score" value={formatUniqueness(item)} />
                <Detail
                  label="Contextual relevance"
                  value={item.reply.contextual_relevance.toFixed(2)}
                />
                <Detail
                  label="Max similarity"
                  value={item.uniqueness ? item.uniqueness.max_similarity.toFixed(2) : '—'}
                />
                <Detail label="Language" value={item.reply.response_language} />
                <Detail label="Attempts" value={String(item.attempts)} />
              </dl>
            ) : null}
            {uniquenessHelp ? (
              <p className="text-xs text-muted">
                <span className="font-medium text-text">Uniqueness score:</span> {uniquenessHelp}
              </p>
            ) : null}
            {item.low_uniqueness ? (
              <p className="text-xs text-warning">
                Low uniqueness: still similar to an earlier reply after the maximum attempts.
              </p>
            ) : null}
          </section>

          {lastAction === 'edit' && mutation.isSuccess ? (
            <div role="status" className="rounded-xl border border-info/30 bg-info/10 p-3 text-sm text-text">
              Edit saved and re-checked: guardrail{' '}
              <strong>{item.guardrail_status ?? 'unknown'}</strong>
              {findings.length > 0 ? ` with ${findings.length} finding(s)` : ''}. Approve the edited
              reply to make it publishable.
            </div>
          ) : null}

          <section className="space-y-2">
            <SectionTitle>Publishing (Mock GBP)</SectionTitle>
            <dl className="grid grid-cols-2 gap-3">
              <div>
                <dt className="text-xs text-muted">Status</dt>
                <dd>
                  <Badge variant={PUBLISHING_BADGE[item.publishing_status]}>
                    {item.publishing_status}
                  </Badge>
                </dd>
              </div>
              <Detail label="Published date" value={formatDateTime(item.published_at)} />
              {item.published_reply_id ? (
                <Detail label="GBP reply id (mock)" value={item.published_reply_id} />
              ) : null}
              {item.rejection_reason ? (
                <Detail label="Rejection reason" value={item.rejection_reason} />
              ) : null}
            </dl>
            {item.status === 'Success' && item.error_details ? (
              <ErrorMessage title="Publishing error" error={{ message: item.error_details }} />
            ) : null}
          </section>

          {mutation.isError ? (
            <ErrorMessage title="Action failed" error={mutation.error} />
          ) : null}

          <section className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <SectionTitle>Version history</SectionTitle>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setHistoryOpen((prev) => !prev)}
                aria-expanded={historyOpen}
              >
                <History className="h-4 w-4" aria-hidden="true" />
                {historyOpen ? 'Hide history' : 'History'}
              </Button>
            </div>
            {historyOpen ? (
              historyQuery.isPending ? (
                <p className="text-xs text-muted">Loading version history…</p>
              ) : historyQuery.isError ? (
                <ErrorMessage title="Unable to load version history" error={historyQuery.error} />
              ) : (
                <ul className="space-y-2" aria-label="Response version history">
                  {(historyQuery.data ?? []).map((ver) => (
                    <li
                      key={ver.id}
                      className="space-y-1.5 rounded-xl border border-border bg-surface-muted p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono font-semibold text-text">
                            v{ver.version ?? 1}
                          </span>
                          <Badge variant={ver.is_current ? 'success' : 'neutral'}>
                            {ver.is_current ? 'Current' : 'Historical'}
                          </Badge>
                          {ver.status === 'Failed' ? (
                            <Badge variant="danger">Failed</Badge>
                          ) : (
                            <Badge variant={APPROVAL_BADGE[ver.approval_status]}>
                              {ver.approval_status}
                            </Badge>
                          )}
                          {ver.publishing_status === 'Published' ? (
                            <Badge variant="success">Published</Badge>
                          ) : null}
                          {ver.edited ? <Badge variant="info">Edited</Badge> : null}
                        </div>
                        <span className="text-muted">
                          {formatDateTime(ver.created_at ?? ver.processing_date)}
                        </span>
                      </div>
                      {ver.rejection_reason ? (
                        <p className="text-danger">Rejection reason: {ver.rejection_reason}</p>
                      ) : null}
                      {ver.reply?.generated_response ? (
                        <p className="whitespace-pre-wrap text-text">{ver.reply.generated_response}</p>
                      ) : ver.error_details ? (
                        <p className="text-danger">{ver.error_details}</p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )
            ) : null}
          </section>
        </div>

        <div className="space-y-3 border-t border-border px-6 py-4">
          {mutation.isSuccess && lastAction === 'regenerate' && !regenPreserved ? (
            <div
              role="status"
              className="flex items-center gap-2 rounded-xl border border-success/30 bg-success/10 px-3 py-2 text-xs font-medium text-text"
            >
              <RefreshCw className="h-4 w-4 shrink-0 text-success" aria-hidden="true" />
              <span>Generated new version v{item.version ?? 1}. Previous version preserved in history.</span>
            </div>
          ) : null}
          {regenPreserved ? (
            <div
              role="status"
              className="flex items-center gap-2 rounded-xl border border-warning/30 bg-warning/10 px-3 py-2 text-xs font-medium text-text"
            >
              <AlertTriangle className="h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
              <span>Regeneration failed; your previous response remains current.</span>
            </div>
          ) : null}
          {item.status === 'Success' && mutation.isSuccess && lastAction === 'approve' ? (
            <div
              role="status"
              className="flex items-center gap-2 rounded-xl border border-success/30 bg-success/10 px-3 py-2 text-xs font-medium text-text"
            >
              <Check className="h-4 w-4 shrink-0 text-success" aria-hidden="true" />
              <span>Response approved. You can now publish it using Publish (Mock).</span>
            </div>
          ) : null}
          {item.status === 'Success' && mutation.isSuccess && lastAction === 'reject' ? (
            <div
              role="status"
              className="flex items-center gap-2 rounded-xl border border-warning/30 bg-warning/10 px-3 py-2 text-xs font-medium text-text"
            >
              <XCircle className="h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
              <span>Response rejected.</span>
            </div>
          ) : null}
          {item.status === 'Success' &&
          mutation.isSuccess &&
          lastAction === 'publish' &&
          item.publishing_status === 'Published' ? (
            <div
              role="status"
              className="flex items-center gap-2 rounded-xl border border-success/30 bg-success/10 px-3 py-2 text-xs font-medium text-text"
            >
              <Send className="h-4 w-4 shrink-0 text-success" aria-hidden="true" />
              <span>Response published to Mock GBP.</span>
            </div>
          ) : null}
          {item.status === 'Success' && mode === 'reject' ? (
            <div className="space-y-2">
              <label htmlFor="reject-reason" className="text-xs font-medium text-text">
                Rejection reason (optional)
              </label>
              <input
                id="reject-reason"
                value={reason}
                maxLength={1000}
                onChange={(event) => setReason(event.target.value)}
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
              />
              <div className="flex flex-wrap gap-2">
                <Button variant="danger" disabled={busy} onClick={() => run({ type: 'reject', reason })}>
                  Confirm reject
                </Button>
                <Button variant="secondary" disabled={busy} onClick={() => setMode('view')}>
                  Cancel
                </Button>
              </div>
            </div>
          ) : item.status === 'Success' ? (
            <div className="flex flex-wrap gap-2" aria-label="Approval actions">
              <Button
                variant={allowed.publish ? 'secondary' : 'primary'}
                disabled={busy || !allowed.approve}
                onClick={() => run({ type: 'approve' })}
              >
                <Check className="h-4 w-4" aria-hidden="true" />
                Approve
              </Button>
              <Button
                variant="secondary"
                disabled={busy || !allowed.edit || mode === 'edit'}
                onClick={() => {
                  setDraft(item.reply?.generated_response ?? '')
                  setMode('edit')
                }}
              >
                <Pencil className="h-4 w-4" aria-hidden="true" />
                Edit &amp; approve
              </Button>
              <Button
                variant="danger"
                disabled={busy || !allowed.reject}
                onClick={() => setMode('reject')}
              >
                <XCircle className="h-4 w-4" aria-hidden="true" />
                Reject
              </Button>
              <Button
                variant={allowed.publish ? 'primary' : 'secondary'}
                disabled={busy || !allowed.publish}
                onClick={() => run({ type: 'publish' })}
              >
                <Send className="h-4 w-4" aria-hidden="true" />
                {item.publishing_status === 'Failed' ? 'Retry publish (Mock)' : 'Publish (Mock)'}
              </Button>
            </div>
          ) : null}
          {mode === 'view' && item.status === 'Success' && publishHint ? (
            <p className="text-right text-xs text-muted">{publishHint}</p>
          ) : null}
        </div>
      </aside>
    </div>
  )
}
