import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes, useLocation } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { GenerateRepliesButton } from '@/features/approvals/GenerateRepliesButton'
import * as responsesApi from '@/shared/api/responses'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/responses', () => ({ createResponseJob: vi.fn() }))

function Location() {
  const location = useLocation()
  return <p>at {location.pathname + location.search}</p>
}

function renderButton() {
  return renderWithProviders(
    <Routes>
      <Route path="/results/:jobId" element={<GenerateRepliesButton reviewIntelligenceJobId="ri-1" />} />
      <Route path="/responses" element={<Location />} />
    </Routes>,
    { initialEntries: ['/results/ri-1'] },
  )
}

describe('GenerateRepliesButton', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('starts a reply job and opens its approval queue', async () => {
    vi.mocked(responsesApi.createResponseJob).mockResolvedValue({
      job_id: 'job-9',
      accepted: 3,
      skipped_published: [],
    })
    renderButton()
    await userEvent.setup().click(screen.getByRole('button', { name: /Generate replies/ }))
    expect(responsesApi.createResponseJob).toHaveBeenCalledWith('ri-1')
    expect(await screen.findByText('at /responses?job=job-9')).toBeInTheDocument()
  })

  it('navigates directly to AI Responses when all reviews already have replies', async () => {
    vi.mocked(responsesApi.createResponseJob).mockResolvedValue({
      job_id: null,
      accepted: 0,
      skipped_published: ['R1', 'R2'],
      message: 'All reviews already have AI responses; no new replies were required.',
    })
    renderButton()
    await userEvent.setup().click(screen.getByRole('button', { name: /Generate replies/ }))

    expect(await screen.findByText('at /responses?alreadyResponded=1')).toBeInTheDocument()
    expect(screen.queryByText(/Could not start reply generation/)).not.toBeInTheDocument()
  })

  it('shows why a job could not start', async () => {
    vi.mocked(responsesApi.createResponseJob).mockRejectedValue({
      status: 503,
      message: 'Agent 4 is not configured (Gemini key or Qdrant unavailable)',
    })
    renderButton()
    await userEvent.setup().click(screen.getByRole('button', { name: /Generate replies/ }))
    expect(await screen.findByText(/Agent 4 is not configured/)).toBeInTheDocument()
    expect(screen.getByText('HTTP 503')).toBeInTheDocument()
  })
})
