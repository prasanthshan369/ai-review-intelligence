import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, X } from 'lucide-react'
import { EvidenceAttributeCard } from '@/features/results/EvidenceAttributeCard'
import { highlightManySegments } from '@/features/results/evidenceHighlight'
import { OverallAnalysisCard } from '@/features/results/OverallAnalysisCard'
import type { ReviewRow } from '@/features/results/selectors'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'

interface EvidenceDrawerProps {
  row: ReviewRow
  /** Configured attributes this review did not mention (PDF A.6: no sentiment assumed). */
  notMentioned?: readonly string[]
  onClose: () => void
}

export function EvidenceDrawer({ row, notMentioned = [], onClose }: EvidenceDrawerProps) {
  const closeButtonRef = useRef<HTMLButtonElement | null>(null)
  const [selectedAttributeIndex, setSelectedAttributeIndex] = useState<number | null>(null)

  useEffect(() => {
    closeButtonRef.current?.focus()
  }, [row.review_id])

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

  const analysis = row.status === 'Success' ? row.result.analysis : null
  const attributes = row.result.attributes ?? []
  const evidenceIssues = row.result.evidence_issues ?? []

  const activeQuotes =
    selectedAttributeIndex !== null && attributes[selectedAttributeIndex]
      ? [attributes[selectedAttributeIndex].evidence]
      : attributes.map((attr) => attr.evidence)

  const highlightedReview = highlightManySegments(row.review_text, activeQuotes)

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="fixed inset-0 bg-bg/80 backdrop-blur-xs"
        aria-hidden="true"
        onClick={onClose}
      />

      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="evidence-drawer-title"
        className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-border bg-surface text-text shadow-xl"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-6 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="evidence-drawer-title" className="font-mono text-base font-semibold text-text">
                {row.review_id}
              </h2>
              <Badge variant={row.status === 'Success' ? 'success' : 'danger'}>
                {row.status}
              </Badge>
            </div>
            {row.status === 'Success' ? (
              <p className="mt-1 text-xs text-muted">
                {row.business_name} ·{' '}
                {row.star_rating !== null ? `${row.star_rating} ★` : 'No rating'}
                {row.reviewer_name ? ` · ${row.reviewer_name}` : ''}
                {row.review_date ? ` · ${row.review_date}` : ''}
              </p>
            ) : null}
          </div>

          <Button
            ref={closeButtonRef}
            variant="ghost"
            size="sm"
            aria-label="Close review details"
            onClick={onClose}
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto p-6">
          {row.status === 'Failed' || !analysis ? (
            <ErrorMessage
              title="Analysis failed"
              error={{ message: row.error ?? 'Review analysis failed without details.' }}
            />
          ) : (
            <>
              <Card padding="sm" className="bg-surface-muted">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">
                    Full review &amp; highlighted evidence
                  </h3>
                  {selectedAttributeIndex !== null ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setSelectedAttributeIndex(null)}
                    >
                      Highlight all quotes
                    </Button>
                  ) : null}
                </div>
                <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-text">
                  {highlightedReview.length > 0
                    ? highlightedReview.map((seg, idx) =>
                        seg.match ? (
                          <mark
                            key={idx}
                            className="rounded bg-warning/25 px-0.5 font-medium text-text"
                          >
                            {seg.text}
                          </mark>
                        ) : (
                          <span key={idx}>{seg.text}</span>
                        ),
                      )
                    : 'Review text unavailable'}
                </p>
              </Card>

              {evidenceIssues.length > 0 ? (
                <div
                  role="status"
                  className="rounded-xl border border-warning/30 bg-warning/10 p-4 text-sm text-text"
                >
                  <div className="flex items-center gap-2 font-semibold text-warning">
                    <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>Evidence validation warnings ({evidenceIssues.length})</span>
                  </div>
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-warning">
                    {evidenceIssues.map((issue, idx) => (
                      <li key={idx}>{issue}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <OverallAnalysisCard analysis={analysis} />

              <section className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-text">
                    Attribute Sentiments ({attributes.length})
                  </h3>
                </div>

                {attributes.length === 0 ? (
                  <Card padding="sm">
                    <p className="text-sm text-muted">No attributes mentioned in this review.</p>
                  </Card>
                ) : (
                  <div className="space-y-3">
                    {attributes.map((attr, idx) => (
                      <EvidenceAttributeCard
                        key={`${attr.attribute_id}-${idx}`}
                        attr={attr}
                        reviewText={row.review_text}
                        isFocused={selectedAttributeIndex === idx}
                        onToggleFocus={() =>
                          setSelectedAttributeIndex(selectedAttributeIndex === idx ? null : idx)
                        }
                      />
                    ))}
                  </div>
                )}
              </section>

              {notMentioned.length > 0 ? (
                <section aria-label="Not mentioned attributes" className="space-y-2">
                  <h3 className="text-sm font-semibold text-text">
                    Not mentioned ({notMentioned.length}) · no sentiment assumed
                  </h3>
                  <div className="flex flex-wrap gap-1.5">
                    {notMentioned.map((name) => (
                      <Badge key={name} variant="neutral" className="px-2 py-0.5">
                        {name}
                      </Badge>
                    ))}
                  </div>
                </section>
              ) : null}
            </>
          )}
        </div>
      </aside>
    </div>
  )
}
