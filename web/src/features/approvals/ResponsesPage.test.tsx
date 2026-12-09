import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ResponsesPage } from '@/features/approvals/ResponsesPage'
import * as responsesApi from '@/shared/api/responses'
import type { JobStatusResponse } from '@/shared/api/types'
import { makeResponse } from '@/test/responseFixtures'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/responses', () => ({
  RESPONSE_LIST_LIMIT: 500,
  listResponses: vi.fn(),
  getResponseJob: vi.fn(),
  approveResponse: vi.fn(),
  rejectResponse: vi.fn(),
  editResponse: vi.fn(),
  publishResponse: vi.fn(),
  downloadResponseExcel: vi.fn(),
}))

const ITEMS = [
  makeResponse({ id: '1', review_id: 'R201' }),
  makeResponse({
    id: '2',
    review_id: 'B101',
    review_sentiment: 'Negative',
    guardrail_status: 'Flagged',
    guardrail_findings: [{ source: 'rule', category: 'Legal Complaint', reason: "mentions 'court'" }],
    approval_required: true,
    manual_review_reasons: ['Legal Complaint: court'],
  }),
  makeResponse({ id: '3', review_id: 'R203', approval_status: 'Approved', publishing_status: 'Published', published_at: '2026-12-08T09:05:00Z' }),
  makeResponse({ id: '4', review_id: 'R204', approval_status: 'Rejected' }),
]

function job(status: JobStatusResponse['status']): JobStatusResponse {
  return {
    job_id: 'job-9',
    type: 'response',
    status,
    total: 4,
    succeeded: status === 'completed' ? 4 : 0,
    failed: 0,
    error: null,
    created_at: '2026-12-08T09:00:00Z',
    finished_at: null,
    is_demo: false,
  }
}

function tileValue(label: string): string | null | undefined {
  const summary = screen.getByRole('region', { name: 'Response summary' })
  return within(summary).getByText(label).parentElement?.querySelector('p')?.textContent
}

describe('ResponsesPage', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('shows dashboard counts and the Pending queue by default', async () => {
    vi.mocked(responsesApi.listResponses).mockResolvedValue(ITEMS)
    renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses'] })

    expect(await screen.findByRole('region', { name: 'Response summary' })).toBeInTheDocument()
    expect(screen.getByText('4 responses · 1 rejected')).toBeInTheDocument()
    expect(tileValue('Pending approval')).toBe('2')
    expect(tileValue('Flagged')).toBe('1')
    expect(tileValue('Published (Mock)')).toBe('1')
    expect(screen.getByText('GBP publishing: Mock')).toBeInTheDocument()

    expect(screen.getByRole('row', { name: 'Open response for review R201' })).toBeInTheDocument()
    expect(screen.queryByRole('row', { name: 'Open response for review R203' })).toBeNull()
    expect(responsesApi.listResponses).toHaveBeenCalledWith({ jobId: null })
  })

  it('filters by Flagged, Approved and Rejected', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.listResponses).mockResolvedValue(ITEMS)
    renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses'] })
    await screen.findByRole('region', { name: 'Response summary' })

    await user.click(screen.getByRole('button', { name: 'Flagged' }))
    expect(screen.getByRole('row', { name: 'Open response for review B101' })).toBeInTheDocument()
    expect(screen.queryByRole('row', { name: 'Open response for review R201' })).toBeNull()

    await user.click(screen.getByRole('button', { name: 'Approved' }))
    expect(screen.getByRole('row', { name: 'Open response for review R203' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Rejected' }))
    expect(screen.getByRole('row', { name: 'Open response for review R204' })).toBeInTheDocument()
  })

  it('waits for a running reply job before listing its responses', async () => {
    vi.mocked(responsesApi.getResponseJob).mockResolvedValue(job('running'))
    renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses?job=job-9'] })

    expect(await screen.findByText(/Generating replies for 4 reviews/)).toBeInTheDocument()
    expect(responsesApi.listResponses).not.toHaveBeenCalled()
  })

  it('lists one job after it completes and offers the Excel download', async () => {
    vi.mocked(responsesApi.getResponseJob).mockResolvedValue(job('completed'))
    vi.mocked(responsesApi.listResponses).mockResolvedValue(ITEMS)
    renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses?job=job-9'] })

    await waitFor(() => expect(responsesApi.listResponses).toHaveBeenCalledWith({ jobId: 'job-9' }))
    expect(await screen.findByRole('button', { name: /Download Excel/ })).toBeInTheDocument()
  })

  it('shows a failed reply job', async () => {
    vi.mocked(responsesApi.getResponseJob).mockResolvedValue({ ...job('failed'), error: 'LLMRateLimitError' })
    renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses?job=job-9'] })
    expect(await screen.findByText('LLMRateLimitError')).toBeInTheDocument()
  })

  it('shows a readable error when the list fails', async () => {
    vi.mocked(responsesApi.listResponses).mockRejectedValue({ status: 503, message: 'Agent 4 is not configured' })
    renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses'] })
    expect(await screen.findByText('Agent 4 is not configured')).toBeInTheDocument()
  })
})

describe('ResponsesPage summary tiles and attention cue', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('tiles switch the queue filter and open publishing history', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.listResponses).mockResolvedValue(ITEMS)
    renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses'] })
    const summary = await screen.findByRole('region', { name: 'Response summary' })

    await user.click(within(summary).getByRole('button', { name: /Flagged/ }))
    expect(screen.getByRole('button', { name: 'Flagged', pressed: true })).toBeInTheDocument()
    expect(screen.getByRole('row', { name: 'Open response for review B101' })).toBeInTheDocument()
    expect(screen.queryByRole('row', { name: 'Open response for review R201' })).toBeNull()

    await user.click(within(summary).getByRole('button', { name: /Published \(Mock\)/ }))
    expect(screen.getByRole('tab', { name: 'Publishing history' })).toHaveAttribute('aria-selected', 'true')
  })

  it('marks flagged pending rows as needing attention', async () => {
    vi.mocked(responsesApi.listResponses).mockResolvedValue(ITEMS)
    renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses'] })
    const flaggedRow = await screen.findByRole('row', { name: 'Open response for review B101' })
    expect(within(flaggedRow).getByLabelText('Needs attention: guardrail flagged')).toBeInTheDocument()
    const routineRow = screen.getByRole('row', { name: 'Open response for review R201' })
    expect(within(routineRow).queryByLabelText(/Needs attention/)).toBeNull()
  })

  it('shows the already-responded notice when redirected with alreadyResponded=1', async () => {
    vi.mocked(responsesApi.listResponses).mockResolvedValue(ITEMS)

    renderWithProviders(<ResponsesPage />, {
      routePath: '/responses',
      initialEntries: ['/responses?alreadyResponded=1'],
    })

    const notice = await screen.findByRole('status')
    expect(notice).toHaveTextContent(
      'All reviews already have AI responses. You can view them in AI Responses.',
    )
  })
})
