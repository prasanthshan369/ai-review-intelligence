import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ResponsesPage } from '@/features/approvals/ResponsesPage'
import { formatDateTime, MOCK_PUBLISH_NOTICE } from '@/features/approvals/responseSelectors'
import * as responsesApi from '@/shared/api/responses'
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

const PUBLISHED = makeResponse({
  id: 'p1',
  review_id: 'R201',
  approval_status: 'Approved',
  publishing_status: 'Published',
  published_at: '2026-12-08T09:05:00Z',
  published_reply_id: 'mock-gbp-reply-abc',
})
const FAILED = makeResponse({
  id: 'f1',
  review_id: 'R211',
  approval_status: 'Approved',
  publishing_status: 'Failed',
  published_at: null,
  error_details: 'Mock GBP publish failed: GBP Location ID is required to publish',
})
const APPROVED = makeResponse({ id: 'a1', review_id: 'R202', approval_status: 'Approved' })
const PENDING = makeResponse({ id: 'q1', review_id: 'R203' })

async function openHistory(items = [PUBLISHED, FAILED, APPROVED, PENDING]) {
  const user = userEvent.setup()
  vi.mocked(responsesApi.listResponses).mockResolvedValue(items)
  renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses'] })
  await screen.findByRole('region', { name: 'Response summary' })
  await user.click(screen.getByRole('tab', { name: 'Publishing history' }))
  return { user, panel: screen.getByRole('tabpanel') }
}

describe('Publishing history', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('keeps the approval queue as the default tab', async () => {
    vi.mocked(responsesApi.listResponses).mockResolvedValue([PUBLISHED, PENDING])
    renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses'] })
    await screen.findByRole('region', { name: 'Response summary' })
    expect(screen.getByRole('tab', { name: 'Approval queue' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('row', { name: 'Open response for review R203' })).toBeInTheDocument()
  })

  it('shows the demo notice and only real publish attempts', async () => {
    const { panel } = await openHistory()
    const p = within(panel)
    expect(p.getByText(MOCK_PUBLISH_NOTICE)).toBeInTheDocument()
    expect(MOCK_PUBLISH_NOTICE).toBe(
      'Demo Mode: Responses are recorded by the Mock GBP Publisher. They are NOT published to a real Google Business Profile.',
    )
    expect(p.getByRole('row', { name: /review R201/ })).toBeInTheDocument()
    expect(p.getByRole('row', { name: /review R211/ })).toBeInTheDocument()
    expect(p.queryByRole('row', { name: /review R202/ })).toBeNull()
    expect(p.queryByRole('row', { name: /review R203/ })).toBeNull()
  })

  it('shows Published (Mock), date, publisher and reply id for a published row', async () => {
    const { panel } = await openHistory()
    const row = within(within(panel).getByRole('row', { name: /review R201/ }))
    expect(row.getByText('Published (Mock)')).toBeInTheDocument()
    expect(row.getByText('Mock GBP')).toBeInTheDocument()
    expect(row.getByText('mock-gbp-reply-abc')).toBeInTheDocument()
    expect(row.getByText(formatDateTime('2026-12-08T09:05:00Z'))).toBeInTheDocument()
    expect(row.getByText('Good Staff')).toBeInTheDocument()
  })

  it('shows "—" instead of a date and the error for a failed attempt', async () => {
    const { panel } = await openHistory()
    const row = within(within(panel).getByRole('row', { name: /review R211/ }))
    expect(row.getByText('Failed')).toBeInTheDocument()
    expect(row.getByText('—')).toBeInTheDocument()
    expect(row.getByText(/GBP Location ID is required/)).toBeInTheDocument()
  })

  it('filters Published and Failed', async () => {
    const { user, panel } = await openHistory()
    const p = within(panel)
    await user.click(p.getByRole('button', { name: 'Failed' }))
    expect(p.queryByRole('row', { name: /review R201/ })).toBeNull()
    expect(p.getByRole('row', { name: /review R211/ })).toBeInTheDocument()
    await user.click(p.getByRole('button', { name: 'Published' }))
    expect(p.getByRole('row', { name: /review R201/ })).toBeInTheDocument()
    expect(p.queryByRole('row', { name: /review R211/ })).toBeNull()
  })

  it('shows an empty state when nothing was published', async () => {
    const { panel } = await openHistory([APPROVED, PENDING])
    expect(within(panel).getByText(/No publishing history yet/)).toBeInTheDocument()
  })

  it('refreshes the list after a successful mock publish', async () => {
    const published = {
      ...APPROVED,
      publishing_status: 'Published' as const,
      published_at: '2026-12-08T10:00:00Z',
      published_reply_id: 'mock-gbp-reply-new',
    }
    const { user } = await openHistory()
    // Server behaviour: after the publish, the list returns the published record.
    vi.mocked(responsesApi.publishResponse).mockImplementation(async () => {
      vi.mocked(responsesApi.listResponses).mockResolvedValue([PUBLISHED, FAILED, published, PENDING])
      return published
    })
    const callsBefore = vi.mocked(responsesApi.listResponses).mock.calls.length
    await user.click(screen.getByRole('tab', { name: 'Approval queue' }))
    await user.click(screen.getByRole('button', { name: 'Approved' }))
    await user.click(screen.getByRole('row', { name: 'Open response for review R202' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /Publish \(Mock\)/ }))
    await within(screen.getByRole('dialog')).findByText('mock-gbp-reply-new')
    expect(responsesApi.publishResponse).toHaveBeenCalledWith('a1')
    await vi.waitFor(() =>
      expect(vi.mocked(responsesApi.listResponses).mock.calls.length).toBeGreaterThan(callsBefore),
    )
    await user.keyboard('{Escape}')
    await user.click(screen.getByRole('tab', { name: 'Publishing history' }))
    expect(
      within(screen.getByRole('tabpanel')).getByRole('row', { name: /review R202/ }),
    ).toBeInTheDocument()
  })
})
