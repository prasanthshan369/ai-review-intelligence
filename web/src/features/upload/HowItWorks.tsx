import {
  Activity,
  ArrowRight,
  BarChart3,
  FileSpreadsheet,
  Languages,
  Loader2,
  MessageSquareReply,
  PlayCircle,
  ShieldCheck,
  Tags,
  UserCheck,
  type LucideIcon,
} from 'lucide-react'

const STEPS = [
  {
    title: 'Upload reviews',
    text: 'Drop a raw .xlsx review sheet or exported analysis workbook.',
  },
  {
    title: 'Review analysis',
    text: 'Detects sentiment, business attributes, and supporting evidence.',
  },
  {
    title: 'Replies & approvals',
    text: 'Generates brand-voice replies for human approval before publishing.',
  },
] as const

interface AgentPoint {
  Icon: LucideIcon
  text: string
}

interface AgentGuide {
  stage: string
  title: string
  Icon: LucideIcon
  points: readonly AgentPoint[]
}

const AGENT_GUIDES: readonly AgentGuide[] = [
  {
    stage: 'Step 1 · Analyze',
    title: 'Sentiment & Attribute Agent',
    Icon: BarChart3,
    points: [
      {
        Icon: Activity,
        text: 'Detects overall and aspect-level sentiment across every review.',
      },
      {
        Icon: Tags,
        text: 'Matches feedback to category and custom brand attributes with exact text evidence.',
      },
      {
        Icon: FileSpreadsheet,
        text: 'Aggregates recurring issues, strengths, and downloadable Excel reports.',
      },
    ],
  },
  {
    stage: 'Step 2 · Respond',
    title: 'Response Intelligence Agent',
    Icon: MessageSquareReply,
    points: [
      {
        Icon: Languages,
        text: 'Drafts tailored, brand-voice replies in the reviewer’s language.',
      },
      {
        Icon: ShieldCheck,
        text: 'Checks reply uniqueness against prior responses and safety guardrails.',
      },
      {
        Icon: UserCheck,
        text: 'Routes negative or flagged replies for human approval before publishing.',
      },
    ],
  },
]

const REQUIRED_COLUMNS = [
  'Review ID',
  'Business Name',
  'Brand Name',
  'Business Category',
  'Review Text',
  'Star Rating',
]
const OPTIONAL_COLUMNS = ['GBP Location ID', 'Reviewer Name', 'Review Date', 'Business Description']

interface HowItWorksProps {
  /** Runs the demo flow with the bundled sample workbook. */
  onTrySample?: () => void
  isTryingSample?: boolean
  disabled?: boolean
  sampleError?: string | null
}

/** The one place that uses the brand gradient; all text stays full white for contrast. */
export function HowItWorks({
  onTrySample,
  isTryingSample = false,
  disabled = false,
  sampleError,
}: HowItWorksProps) {
  return (
    <section
      aria-label="How it works"
      className="hero-gradient flex h-full flex-col gap-5 rounded-xl p-6 shadow-sm"
    >
      <div className="space-y-3">
        <h2 className="text-base font-semibold">How it works</h2>
        <ol className="space-y-2.5">
          {STEPS.map((step, index) => (
            <li key={step.title} className="flex gap-3">
              <span
                aria-hidden="true"
                className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-current/40 text-xs font-semibold"
              >
                {index + 1}
              </span>
              <div>
                <p className="text-sm font-semibold">{step.title}</p>
                <p className="mt-0.5 text-xs leading-relaxed opacity-80">{step.text}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>

      <div className="grid flex-1 grid-cols-1 gap-3 sm:grid-cols-2">
        {AGENT_GUIDES.map(({ stage, title, Icon, points }, index) => (
          <div
            key={title}
            className="flex flex-col justify-start gap-3.5 rounded-xl border border-current/15 bg-current/5 p-4"
          >
            <div className="space-y-2 border-b border-current/10 pb-3">
              <div className="flex items-center justify-between gap-2 text-[10px] font-semibold uppercase tracking-wider opacity-75">
                <span>{stage}</span>
                {index === 0 ? (
                  <ArrowRight className="h-3.5 w-3.5 shrink-0 opacity-70" aria-hidden="true" />
                ) : null}
              </div>
              <div className="flex items-center gap-2.5">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-current/20 bg-current/10">
                  <Icon className="h-4 w-4 opacity-90" aria-hidden="true" />
                </span>
                <h3 className="text-[11px] font-semibold uppercase tracking-wide">{title}</h3>
              </div>
            </div>
            <ul className="space-y-2.5 text-xs leading-relaxed opacity-85">
              {points.map(({ Icon: PointIcon, text }) => (
                <li key={text} className="flex items-start gap-2.5">
                  <PointIcon
                    className="mt-0.5 h-3.5 w-3.5 shrink-0 opacity-75"
                    aria-hidden="true"
                  />
                  <span>{text}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      <div className="mt-auto space-y-3 rounded-xl border border-current/15 bg-current/5 p-4">
        <dl className="space-y-1 text-xs leading-relaxed">
          <div>
            <dt className="inline font-semibold">Required: </dt>
            <dd className="inline opacity-85">{REQUIRED_COLUMNS.join(', ')}</dd>
          </div>
          <div>
            <dt className="inline font-semibold">Optional: </dt>
            <dd className="inline opacity-85">{OPTIONAL_COLUMNS.join(', ')}</dd>
          </div>
        </dl>

        {onTrySample ? (
          <div className="space-y-1.5">
            <button
              type="button"
              onClick={onTrySample}
              disabled={isTryingSample || disabled}
              aria-busy={isTryingSample}
              className="hero-button inline-flex w-full items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-70"
            >
              {isTryingSample ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <PlayCircle className="h-4 w-4" aria-hidden="true" />
              )}
              {isTryingSample ? 'Preparing demo...' : 'Try with sample data'}
            </button>
            <p className="text-center text-[11px] opacity-75">
              9 sample reviews across 5 categories · Runs on simulated AI
            </p>
          </div>
        ) : null}
      </div>

      {sampleError ? (
        <p
          role="alert"
          className="rounded-lg border border-current/25 bg-current/10 px-3 py-2 text-xs font-medium"
        >
          {sampleError}
        </p>
      ) : null}
    </section>
  )
}
