import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ResponsesPage } from '@/features/approvals/ResponsesPage'
import * as responsesApi from '@/shared/api/responses'
import type { ResponseItem } from '@/shared/api/types'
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

const FLAGGED = makeResponse({
  id: 'b101',
  review_id: 'B101',
  review_sentiment: 'Negative',
  guardrail_status: 'Flagged',
  guardrail_findings: [{ source: 'rule', category: 'Legal Complaint', reason: "review mentions 'consumer court'" }],
  approval_required: true,
  manual_review_reasons: ['Negative review requires human approval'],
  review: {
    review_id: 'B101',
    business_name: 'ABC Bank - T Nagar',
    star_rating: 1,
    review_text: 'You charged me twice. Refund now or I am going to consumer court!',
    reviewer_name: 'Vikram',
    review_date: null,
  },
})

/** Simulate the server: publishing changes what the (refetched) list returns. */
function serverPublishes(result: ResponseItem) {
  vi.mocked(responsesApi.publishResponse).mockImplementation(async () => {
    vi.mocked(responsesApi.listResponses).mockResolvedValue([result])
    return result
  })
}

async function openDrawer(items: ResponseItem[], reviewId: string, filter = 'All') {
  const user = userEvent.setup()
  vi.mocked(responsesApi.listResponses).mockResolvedValue(items)
  renderWithProviders(<ResponsesPage />, { initialEntries: ['/responses'] })
  await screen.findByRole('region', { name: 'Response summary' })
  await user.click(screen.getByRole('button', { name: filter }))
  await user.click(screen.getByRole('row', { name: `Open response for review ${reviewId}` }))
  return { user, dialog: screen.getByRole('dialog') }
}

describe('ResponseDrawer', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('shows review, sentiment, issues, reply, uniqueness and publishing details', async () => {
    const { dialog } = await openDrawer([FLAGGED], 'B101')
    const d = within(dialog)
    expect(d.getByText(/consumer court!/)).toBeInTheDocument()
    expect(d.getByText('Negative')).toBeInTheDocument()
    expect(d.getByText('Legal Complaint')).toBeInTheDocument()
    expect(d.getByText('Negative review requires human approval')).toBeInTheDocument()
    expect(d.getByText(FLAGGED.reply!.generated_response)).toBeInTheDocument()
    expect(d.getByText('0.80')).toBeInTheDocument()
    expect(d.getByText('Contextual relevance')).toBeInTheDocument()
    expect(d.getByText('0.90')).toBeInTheDocument()
    expect(d.getByText('Publishing (Mock GBP)')).toBeInTheDocument()
    expect(d.getByRole('button', { name: /Publish \(Mock\)/ })).toBeDisabled()
  })

  it('approves and updates the row from the server response', async () => {
    vi.mocked(responsesApi.approveResponse).mockResolvedValue({ ...FLAGGED, approval_status: 'Approved' })
    const { user, dialog } = await openDrawer([FLAGGED], 'B101')
    await user.click(within(dialog).getByRole('button', { name: /Approve$/ }))

    expect(responsesApi.approveResponse).toHaveBeenCalledWith('b101')
    expect(await within(dialog).findByText('Approved')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: /Publish \(Mock\)/ })).toBeEnabled()
  })

  it('shows the backend 409 message when an action is not allowed', async () => {
    vi.mocked(responsesApi.approveResponse).mockRejectedValue({
      status: 409,
      message: 'Only a Pending response can be approved (current: Approved)',
    })
    const { user, dialog } = await openDrawer([FLAGGED], 'B101')
    await user.click(within(dialog).getByRole('button', { name: /Approve$/ }))
    expect(await within(dialog).findByText(/Only a Pending response can be approved/)).toBeInTheDocument()
    expect(within(dialog).getByText('HTTP 409')).toBeInTheDocument()
  })

  it('edit saves, shows the re-check result and returns to Pending', async () => {
    const newText = "We're sorry about the duplicate charge. Please contact our branch team."
    vi.mocked(responsesApi.editResponse).mockResolvedValue({
      ...FLAGGED,
      edited: true,
      reply: { ...FLAGGED.reply!, generated_response: newText },
      manual_review_reasons: ['Edited by a human reviewer; approve the edited reply explicitly'],
    })
    const { user, dialog } = await openDrawer([FLAGGED], 'B101')
    const d = within(dialog)
    await user.click(d.getByRole('button', { name: /Edit & approve/ }))
    const editor = d.getByLabelText(/Edit reply/)
    await user.clear(editor)
    // paste, not type: typing ~70 characters key by key is slow under parallel jsdom runs
    await user.click(editor)
    await user.paste(`  ${newText}  `)
    await user.click(d.getByRole('button', { name: 'Save & re-check' }))

    expect(responsesApi.editResponse).toHaveBeenCalledWith('b101', newText)
    expect(await d.findByText(/Edit saved and re-checked/)).toBeInTheDocument()
    expect(d.getByText(newText)).toBeInTheDocument()
    expect(d.getByText('Edited')).toBeInTheDocument()
    expect(d.getByRole('button', { name: /Approve$/ })).toBeEnabled()
  })

  it('blocks saving an empty edit', async () => {
    const { user, dialog } = await openDrawer([FLAGGED], 'B101')
    const d = within(dialog)
    await user.click(d.getByRole('button', { name: /Edit & approve/ }))
    await user.clear(d.getByLabelText(/Edit reply/))
    expect(d.getByRole('button', { name: 'Save & re-check' })).toBeDisabled()
  })

  it('rejects with a reason', async () => {
    vi.mocked(responsesApi.rejectResponse).mockResolvedValue({
      ...FLAGGED,
      approval_status: 'Rejected',
      rejection_reason: 'tone',
    })
    const { user, dialog } = await openDrawer([FLAGGED], 'B101')
    const d = within(dialog)
    await user.click(d.getByRole('button', { name: /Reject/ }))
    await user.type(d.getByLabelText(/Rejection reason/), 'tone')
    await user.click(d.getByRole('button', { name: 'Confirm reject' }))
    expect(responsesApi.rejectResponse).toHaveBeenCalledWith('b101', 'tone')
    expect(await d.findByText('Rejected')).toBeInTheDocument()
    expect(d.getByText('tone')).toBeInTheDocument()
  })

  it('publishes through the mock and shows a publish failure with retry', async () => {
    const approved = { ...FLAGGED, approval_status: 'Approved' as const }
    serverPublishes({
      ...approved,
      publishing_status: 'Failed',
      error_details: 'Mock GBP publish failed: GBP Location ID is required to publish',
    })
    const { user, dialog } = await openDrawer([approved], 'B101')
    const d = within(dialog)
    await user.click(d.getByRole('button', { name: /Publish \(Mock\)/ }))
    // The error shows in the "What to do" guidance and in the publishing section.
    expect(await d.findAllByText(/GBP Location ID is required/)).toHaveLength(2)
    expect(d.getByRole('status', { name: 'What to do' })).toHaveTextContent('Mock publish failed')
    expect(d.getByRole('button', { name: /Retry publish \(Mock\)/ })).toBeEnabled()
  })

  it('shows publish success with date and mock reply id', async () => {
    const approved = { ...FLAGGED, approval_status: 'Approved' as const }
    serverPublishes({
      ...approved,
      publishing_status: 'Published',
      published_at: '2026-12-08T09:05:00Z',
      published_reply_id: 'mock-gbp-reply-abc',
    })
    const { user, dialog } = await openDrawer([approved], 'B101')
    await user.click(within(dialog).getByRole('button', { name: /Publish \(Mock\)/ }))
    expect(await within(dialog).findByText('mock-gbp-reply-abc')).toBeInTheDocument()
    expect(within(dialog).getByText('Published')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: /Approve$/ })).toBeDisabled()
  })

  it('shows the failure reason and no actions for a generation failure', async () => {
    const failed = makeResponse({
      id: 'f1',
      review_id: 'R209',
      status: 'Failed',
      reply: null,
      uniqueness: null,
      guardrail_status: null,
      error_details: 'Agent 3 analysis failed: LLMServerError',
    })
    const { dialog } = await openDrawer([failed], 'R209')
    expect(within(dialog).getAllByText(/Agent 3 analysis failed/).length).toBeGreaterThan(0)
    expect(within(dialog).queryByRole('button', { name: /Approve$/ })).toBeNull()
  })
})

describe('ResponseDrawer guidance', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('shows what to do, explains uniqueness and why Publish is disabled', async () => {
    const { dialog } = await openDrawer([FLAGGED], 'B101')
    const d = within(dialog)
    expect(d.getByRole('status', { name: 'What to do' })).toHaveTextContent(
      'Flagged (Legal Complaint)',
    )
    expect(d.getByText(/1.00 means completely different/)).toBeInTheDocument()
    expect(d.getByText('Publish becomes available after you approve the reply.')).toBeInTheDocument()
    expect(d.getByRole('region', { name: 'Guardrail findings' })).toBeInTheDocument()
    expect(d.getByRole('region', { name: 'Why approval is required' })).toBeInTheDocument()
  })
})
