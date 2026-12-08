import { BarChart3, Download, Loader2, MessageSquareReply, PlayCircle } from 'lucide-react'
import { DEMO_WORKBOOK_URL } from '@/features/upload/demoSample'

const STEPS = [
  {
    title: 'Upload reviews',
    text: 'One row per Google review in an .xlsx file.',
  },
  {
    title: 'Review analysis',
    text: 'Sentiment, business attributes and the review text that supports each result.',
  },
  {
    title: 'Replies & approvals',
    text: 'Generate unique replies, check flagged ones, approve and publish (Mock GBP).',
  },
] as const

const REQUIRED_COLUMNS = [
  'Review ID',
  'Business Name',
  'Brand Name',
  'Business Category',
  'Review Text',
  'Star Rating',
]
const OPTIONAL_COLUMNS = ['GBP Location ID', 'Reviewer Name', 'Review Date', 'Business Description']

const AGENT_GUIDES = [
  {
    title: 'Review Sentiment & Attribute Intelligence',
    Icon: BarChart3,
    points: [
      'Detects overall and aspect-level sentiment across every review.',
      'Matches feedback to category and custom brand attributes with exact text evidence.',
      'Aggregates attribute importance, recurring issues/strengths, and Excel reports.',
    ],
  },
  {
    title: 'Review Response Intelligence',
    Icon: MessageSquareReply,
    points: [
      'Drafts tailored, brand-voice replies in the reviewer’s language.',
      'Checks uniqueness against prior replies and screens safety guardrails.',
      'Routes negative or flagged replies for human approval before Mock GBP publishing.',
    ],
  },
] as const

interface HowItWorksProps {
  /** Runs the normal upload flow with the bundled demo workbook. */
  onTrySample?: () => void
  isTryingSample?: boolean
  sampleError?: string | null
}

/** The one place that uses the brand gradient; all text stays full white for contrast. */
export function HowItWorks({ onTrySample, isTryingSample = false, sampleError }: HowItWorksProps) {
  return (
    <section
      aria-label="How it works"
      className="hero-gradient flex h-full flex-col gap-5 rounded-xl p-6 shadow-sm"
    >
      <h2 className="text-base font-semibold">How it works</h2>
      <ol className="grid gap-4 sm:grid-cols-3 lg:grid-cols-1 lg:gap-6">
        {STEPS.map((step, index) => (
          <li key={step.title} className="flex gap-3">
            <span
              aria-hidden="true"
              className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-current text-xs font-semibold"
            >
              {index + 1}
            </span>
            <div>
              <p className="text-sm font-semibold">{step.title}</p>
              <p className="mt-0.5 text-sm">{step.text}</p>
            </div>
          </li>
        ))}
      </ol>
      <div className="my-auto grid grid-cols-1 gap-3 sm:grid-cols-2">
        {AGENT_GUIDES.map(({ title, Icon, points }) => (
          <div
            key={title}
            className="flex flex-col gap-2.5 rounded-xl border border-current/15 bg-current/5 p-4"
          >
            <div className="flex items-center gap-2">
              <Icon className="h-4 w-4 shrink-0 opacity-85" aria-hidden="true" />
              <h3 className="text-xs font-semibold tracking-wide uppercase">{title}</h3>
            </div>
            <ul className="space-y-1.5 text-xs leading-relaxed opacity-85">
              {points.map((point) => (
                <li key={point} className="flex gap-2">
                  <span aria-hidden="true" className="opacity-60">
                    •
                  </span>
                  <span>{point}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="mt-auto space-y-4 rounded-xl border border-current/15 bg-current/5 p-4">
        <dl className="space-y-1 text-sm">
          <div>
            <dt className="inline font-semibold">Required columns: </dt>
            <dd className="inline">{REQUIRED_COLUMNS.join(', ')}</dd>
          </div>
          <div>
            <dt className="inline font-semibold">Optional: </dt>
            <dd className="inline">{OPTIONAL_COLUMNS.join(', ')}</dd>
          </div>
        </dl>
        <div className={onTrySample ? 'grid grid-cols-1 gap-2 sm:grid-cols-2' : 'flex'}>
          {onTrySample ? (
            <button
              type="button"
              onClick={onTrySample}
              disabled={isTryingSample}
              className="hero-button inline-flex w-full items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-70"
            >
              {isTryingSample ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <PlayCircle className="h-4 w-4" aria-hidden="true" />
              )}
              Try with sample data
            </button>
          ) : null}
          <a
            href={DEMO_WORKBOOK_URL}
            download
            className="hero-button inline-flex w-full items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors"
          >
            <Download className="h-4 w-4" aria-hidden="true" />
            Download sample workbook
          </a>
        </div>
        {onTrySample ? (
          <p className="text-xs opacity-80">
            Sample data: 10 fictional reviews for a demo restaurant brand, including a Tamil
            review and two complaints the guardrails flag. Runs on simulated AI (no live model, no
            API quota); your own uploads use the configured model.
          </p>
        ) : null}
      </div>
      {sampleError ? (
        <p role="alert" className="text-sm font-semibold">
          {sampleError}
        </p>
      ) : null}
    </section>
  )
}
