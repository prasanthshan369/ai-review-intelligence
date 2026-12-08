import { Download } from 'lucide-react'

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

/** The one place that uses the brand gradient; all text stays full white for contrast. */
export function HowItWorks() {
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
      <div className="mt-auto flex flex-wrap items-end justify-between gap-4 border-t border-current/30 pt-4">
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
        <a
          href="/samples/sample_reviews.xlsx"
          download
          className="inline-flex items-center gap-2 rounded-lg bg-surface px-3 py-2 text-sm font-medium text-text transition-colors hover:bg-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-surface focus-visible:ring-offset-2 focus-visible:ring-offset-brand"
        >
          <Download className="h-4 w-4" aria-hidden="true" />
          Download sample workbook
        </a>
      </div>
    </section>
  )
}
