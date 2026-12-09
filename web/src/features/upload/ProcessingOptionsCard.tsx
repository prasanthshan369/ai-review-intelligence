import {
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Loader2,
  MessageSquareReply,
  Sparkles,
} from 'lucide-react'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'

interface ProcessingOptionsCardProps {
  autoGenerateReplies: boolean
  onToggleAutoReplies: (enabled: boolean) => void
  onStartAnalysis: () => void
  onChooseAnotherFile: () => void
  isStarting: boolean
}

const ANALYSIS_FEATURES = [
  'Analyse customer reviews.',
  'Identify Positive, Negative and Neutral sentiment.',
  'Extract review attributes such as service, quality, pricing and customer experience.',
  'Generate structured analysis and insights.',
  'Show results and downloadable Excel report.',
] as const

const REPLY_FEATURES = [
  'Perform the complete Review Analysis first.',
  'Automatically generate personalised AI replies after analysis completes.',
  'Check reply uniqueness and brand voice.',
  'Send generated replies to the approval workflow.',
] as const

export function ProcessingOptionsCard({
  autoGenerateReplies,
  onToggleAutoReplies,
  onStartAnalysis,
  onChooseAnotherFile,
  isStarting,
}: ProcessingOptionsCardProps) {
  const workflowSteps = autoGenerateReplies
    ? ['Upload', 'Review Analysis', 'AI Reply Generation', 'Replies & Approvals']
    : ['Upload', 'Review Analysis', 'Results']

  return (
    <section
      aria-labelledby="processing-workflow-heading"
      className="space-y-3.5 rounded-xl border border-border bg-surface-muted/50 p-4 shadow-sm"
    >
      <div>
        <h2
          id="processing-workflow-heading"
          className="text-sm font-semibold tracking-tight text-text"
        >
          Choose Your Processing Workflow
        </h2>
        <p className="mt-0.5 text-xs text-muted">
          Select how you want to process your customer reviews.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {/* Option 1: Review Analysis (Default) */}
        <button
          type="button"
          aria-pressed={!autoGenerateReplies}
          onClick={() => onToggleAutoReplies(false)}
          className={[
            'flex cursor-pointer flex-col rounded-lg border p-3.5 text-left transition-colors',
            'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 focus-visible:ring-offset-surface',
            !autoGenerateReplies
              ? 'border-brand bg-brand/10'
              : 'border-border bg-surface-muted/40 hover:border-brand/40',
          ].join(' ')}
        >
          <div className="flex w-full items-start justify-between gap-2">
            <div className="flex items-center gap-2">
              <span
                className={[
                  'flex h-7 w-7 shrink-0 items-center justify-center rounded-md transition-colors',
                  !autoGenerateReplies
                    ? 'bg-brand/15 text-brand'
                    : 'bg-info/15 text-info',
                ].join(' ')}
              >
                <BarChart3 className="h-4 w-4" aria-hidden="true" />
              </span>
              <h3 className="text-xs font-semibold text-text">Review Analysis (Default)</h3>
            </div>
            <Badge
              variant={!autoGenerateReplies ? 'info' : 'neutral'}
              className="shrink-0 px-2 py-0.5 text-[11px]"
            >
              {!autoGenerateReplies ? 'Selected' : 'Included'}
            </Badge>
          </div>

          <ul className="mt-3 space-y-1.5 text-xs text-muted">
            {ANALYSIS_FEATURES.map((item) => (
              <li key={item} className="flex items-start gap-1.5">
                <CheckCircle2
                  className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success"
                  aria-hidden="true"
                />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </button>

        {/* Option 2: Automatically Generate AI Replies */}
        <div
          onClick={() => onToggleAutoReplies(true)}
          className={[
            'flex cursor-pointer flex-col rounded-lg border p-3.5 transition-colors',
            autoGenerateReplies
              ? 'border-brand bg-brand/10'
              : 'border-border bg-surface-muted/40 hover:border-brand/40',
          ].join(' ')}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2">
              <span
                className={[
                  'flex h-7 w-7 shrink-0 items-center justify-center rounded-md transition-colors',
                  autoGenerateReplies
                    ? 'bg-brand/15 text-brand'
                    : 'bg-surface-muted text-muted',
                ].join(' ')}
              >
                <MessageSquareReply className="h-4 w-4" aria-hidden="true" />
              </span>
              <span
                id="auto-replies-label"
                className="text-xs font-semibold text-text"
              >
                Automatically Generate AI Replies
              </span>
            </div>

            <div className="flex shrink-0 items-center gap-1.5">
              <span className="text-[11px] font-medium text-muted">
                {autoGenerateReplies ? 'ON' : 'OFF'}
              </span>
              <button
                type="button"
                role="switch"
                aria-checked={autoGenerateReplies}
                aria-labelledby="auto-replies-label"
                aria-describedby="auto-replies-hint"
                onClick={(event) => {
                  event.stopPropagation()
                  onToggleAutoReplies(!autoGenerateReplies)
                }}
                className={[
                  'relative inline-flex h-5 w-9 shrink-0 cursor-pointer items-center rounded-full border transition-colors',
                  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 focus-visible:ring-offset-surface',
                  autoGenerateReplies
                    ? 'border-brand bg-brand'
                    : 'border-border bg-surface-muted',
                ].join(' ')}
              >
                <span
                  className={[
                    'inline-block h-3.5 w-3.5 rounded-full transition-transform',
                    autoGenerateReplies
                      ? 'translate-x-4 bg-brand-foreground'
                      : 'translate-x-0.5 bg-muted',
                  ].join(' ')}
                />
              </button>
            </div>
          </div>

          <ul className="mt-3 space-y-1.5 text-xs text-muted">
            {REPLY_FEATURES.map((item) => (
              <li key={item} className="flex items-start gap-1.5">
                <Sparkles
                  className={[
                    'mt-0.5 h-3.5 w-3.5 shrink-0',
                    autoGenerateReplies ? 'text-brand' : 'text-muted',
                  ].join(' ')}
                  aria-hidden="true"
                />
                <span>{item}</span>
              </li>
            ))}
          </ul>

          <p id="auto-replies-hint" className="mt-3 border-t border-border/60 pt-2 text-[11px] text-muted">
            When enabled, AI replies will be generated automatically after review analysis is complete.
          </p>
        </div>
      </div>

      {/* Workflow path summary */}
      <div
        aria-label="Selected processing workflow"
        className="flex flex-wrap items-center gap-1.5 rounded-lg border border-border bg-surface-muted/60 px-3 py-2 text-xs"
      >
        <span className="mr-1 font-medium text-muted">Flow:</span>
        {workflowSteps.map((step, index) => (
          <span key={step} className="inline-flex items-center gap-1.5">
            {index > 0 ? (
              <ArrowRight className="h-3 w-3 text-muted" aria-hidden="true" />
            ) : null}
            <span
              className={
                index === workflowSteps.length - 1
                  ? 'font-semibold text-text'
                  : 'font-medium text-muted'
              }
            >
              {step}
            </span>
          </span>
        ))}
      </div>

      <div className="space-y-1.5 pt-0.5">
        <Button
          type="button"
          variant="primary"
          className="w-full"
          onClick={onStartAnalysis}
          disabled={isStarting}
        >
          {isStarting ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <Sparkles className="h-4 w-4" aria-hidden="true" />
          )}
          Start Analysis
        </Button>
        <button
          type="button"
          onClick={onChooseAnotherFile}
          disabled={isStarting}
          className="w-full py-1 text-center text-xs font-medium text-muted transition-colors hover:text-text disabled:cursor-not-allowed disabled:opacity-50"
        >
          Choose another file
        </button>
      </div>
    </section>
  )
}

