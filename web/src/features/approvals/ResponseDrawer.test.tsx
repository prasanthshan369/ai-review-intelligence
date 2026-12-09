import { screen, waitFor, within } from '@testing-library/react'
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
  regenerateResponse: vi.fn(),
  getResponseHistory: vi.fn(),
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

  it('confirms and regenerates a Rejected response into v2 and loads version history', async () => {
    const rejected = makeResponse({
      id: 'sg2-v1',
      review_id: 'SG2',
      approval_status: 'Rejected',
      rejection_reason: 'Too generic',
      version: 1,
      is_current: true,
    })
    const v2 = makeResponse({
      id: 'sg2-v2',
      review_id: 'SG2',
      approval_status: 'Pending',
      version: 2,
      is_current: true,
      reply: {
        generated_response: 'Fresh personalised reply v2',
        response_language: 'English',
        contextual_relevance: 0.95,
        approval_required: false,
      },
    })
    let resolveRegen!: (value: ResponseItem) => void
    vi.mocked(responsesApi.regenerateResponse).mockImplementation(
      () =>
        new Promise<ResponseItem>((resolve) => {
          resolveRegen = resolve
        }),
    )
    vi.mocked(responsesApi.getResponseHistory).mockResolvedValue([
      v2,
      { ...rejected, is_current: false },
    ])

    const { user, dialog } = await openDrawer([rejected], 'SG2')
    const d = within(dialog)

    await user.click(d.getByRole('button', { name: 'Regenerate' }))
    expect(d.getByText(/preserved in version history/i)).toBeInTheDocument()
    await user.click(d.getByRole('button', { name: 'Confirm regenerate' }))

    expect(d.getByRole('button', { name: 'Regenerating…' })).toBeDisabled()
    resolveRegen(v2)

    await waitFor(() => expect(responsesApi.regenerateResponse).toHaveBeenCalledWith('sg2-v1'))
    expect(await d.findByText('Fresh personalised reply v2')).toBeInTheDocument()
    expect(d.getByText('v2')).toBeInTheDocument()

    await user.click(d.getByRole('button', { name: 'History' }))
    const historyList = await d.findByRole('list', { name: 'Response version history' })
    expect(within(historyList).getByText('Current')).toBeInTheDocument()
    expect(within(historyList).getByText('Historical')).toBeInTheDocument()
    expect(within(historyList).getByText(/Too generic/)).toBeInTheDocument()
  })

  it('disables Regenerate for Approved and Published responses', async () => {
    const published = makeResponse({
      id: 'sg1-v1',
      review_id: 'SG1',
      approval_status: 'Approved',
      publishing_status: 'Published',
      published_at: '2026-12-09T10:00:00Z',
    })
    const { dialog } = await openDrawer([published], 'SG1')
    expect(within(dialog).getByRole('button', { name: 'Regenerate' })).toBeDisabled()
  })

  it('approves, keeps drawer open, and promotes Publish (Mock) to primary action', async () => {
    vi.mocked(responsesApi.approveResponse).mockResolvedValue({ ...FLAGGED, approval_status: 'Approved' })
    const { user, dialog } = await openDrawer([FLAGGED], 'B101')
    const d = within(dialog)
    await user.click(d.getByRole('button', { name: /Approve$/ }))

    expect(responsesApi.approveResponse).toHaveBeenCalledWith('b101')
    expect(await d.findByText('Approved')).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(d.getByText(/Response approved\. You can now publish it/i)).toBeInTheDocument()
    const publishButton = d.getByRole('button', { name: /Publish \(Mock\)/ })
    expect(publishButton).toBeEnabled()
    expect(publishButton.className).toContain('bg-brand')
    expect(d.getByRole('button', { name: /Approve$/ })).toBeDisabled()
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

  it('edit saves, keeps drawer open, and stays open after subsequent approval', async () => {
    const newText = "We're sorry about the duplicate charge. Please contact our branch team."
    const editedItem: ResponseItem = {
      ...FLAGGED,
      edited: true,
      reply: { ...FLAGGED.reply!, generated_response: newText },
      manual_review_reasons: ['Edited by a human reviewer; approve the edited reply explicitly'],
    }
    vi.mocked(responsesApi.editResponse).mockResolvedValue(editedItem)
    vi.mocked(responsesApi.approveResponse).mockResolvedValue({
      ...editedItem,
      approval_status: 'Approved',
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

    await user.click(d.getByRole('button', { name: /Approve$/ }))
    expect(responsesApi.approveResponse).toHaveBeenCalledWith('b101')
    expect(await d.findByText('Approved')).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(d.getByRole('button', { name: /Publish \(Mock\)/ })).toBeEnabled()
  })

  it('blocks saving an empty edit', async () => {
    const { user, dialog } = await openDrawer([FLAGGED], 'B101')
    const d = within(dialog)
    await user.click(d.getByRole('button', { name: /Edit & approve/ }))
    await user.clear(d.getByLabelText(/Edit reply/))
    expect(d.getByRole('button', { name: 'Save & re-check' })).toBeDisabled()
  })

  it('rejects with a reason and closes the drawer', async () => {
    const rejected: ResponseItem = {
      ...FLAGGED,
      approval_status: 'Rejected',
      rejection_reason: 'tone',
    }
    vi.mocked(responsesApi.rejectResponse).mockImplementation(async () => {
      vi.mocked(responsesApi.listResponses).mockResolvedValue([rejected])
      return rejected
    })
    const { user, dialog } = await openDrawer([FLAGGED], 'B101')
    const d = within(dialog)
    await user.click(d.getByRole('button', { name: /Reject/ }))
    await user.type(d.getByLabelText(/Rejection reason/), 'tone')
    await user.click(d.getByRole('button', { name: 'Confirm reject' }))

    expect(responsesApi.rejectResponse).toHaveBeenCalledWith('b101', 'tone')
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(await screen.findByText(/1 rejected/i)).toBeInTheDocument()
  })

  it('publishes through the mock and keeps drawer open on failure with retry', async () => {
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
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(d.getByRole('status', { name: 'What to do' })).toHaveTextContent('Mock publish failed')
    expect(d.getByRole('button', { name: /Retry publish \(Mock\)/ })).toBeEnabled()
  })

  it('closes the drawer after successful mock publish', async () => {
    const approved = { ...FLAGGED, approval_status: 'Approved' as const }
    serverPublishes({
      ...approved,
      publishing_status: 'Published',
      published_at: '2026-12-08T09:05:00Z',
      published_reply_id: 'mock-gbp-reply-abc',
    })
    const { user, dialog } = await openDrawer([approved], 'B101')
    await user.click(within(dialog).getByRole('button', { name: /Publish \(Mock\)/ }))

    expect(responsesApi.publishResponse).toHaveBeenCalledWith('b101')
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(await screen.findByText('Published')).toBeInTheDocument()
  })

  it('prevents duplicate submissions while an action is processing', async () => {
    let resolveApprove!: (value: ResponseItem) => void
    vi.mocked(responsesApi.approveResponse).mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveApprove = resolve
        }),
    )
    const { user, dialog } = await openDrawer([FLAGGED], 'B101')
    const d = within(dialog)
    const approveBtn = d.getByRole('button', { name: /Approve$/ })

    await user.click(approveBtn)
    expect(approveBtn).toBeDisabled()
    await user.click(approveBtn)
    expect(responsesApi.approveResponse).toHaveBeenCalledTimes(1)

    resolveApprove({ ...FLAGGED, approval_status: 'Approved' })
    expect(await d.findByText('Approved')).toBeInTheDocument()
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

  it('renders a dark semi-transparent backdrop behind the drawer and closes on backdrop click', async () => {
    const { user, dialog } = await openDrawer([FLAGGED], 'B101')
    const container = dialog.parentElement
    expect(container).not.toBeNull()
    const backdrop = container!.querySelector('[aria-hidden="true"]') as HTMLElement | null
    expect(backdrop).not.toBeNull()
    expect(backdrop!.className).toContain('bg-black/55')
    expect(backdrop!.className).not.toContain('bg-bg/')
    expect(dialog.className).toContain('z-10')
    await user.click(backdrop!)
    expect(screen.queryByRole('dialog')).toBeNull()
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
