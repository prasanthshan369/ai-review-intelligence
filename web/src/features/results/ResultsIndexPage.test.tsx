import { screen } from '@testing-library/react'
import { Route, Routes, useParams } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { setLastAnalysisJobId } from '@/features/jobs/lastJobStorage'
import { ResultsIndexPage } from '@/features/results/ResultsIndexPage'
import * as riApi from '@/shared/api/reviewIntelligence'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/reviewIntelligence', () => ({
  getLatestCompletedJob: vi.fn(),
}))

function TargetJobSpy() {
  const { jobId } = useParams<{ jobId: string }>()
  return <p>opened results for {jobId}</p>
}

describe('ResultsIndexPage', () => {
  afterEach(() => {
    window.localStorage.clear()
    vi.resetAllMocks()
  })

  it('redirects to the most recent analysis job stored in localStorage', () => {
    setLastAnalysisJobId('job-recent-42')

    renderWithProviders(
      <Routes>
        <Route path="/results" element={<ResultsIndexPage />} />
        <Route path="/results/:jobId" element={<TargetJobSpy />} />
      </Routes>,
      { initialEntries: ['/results'] },
    )

    expect(screen.getByText('opened results for job-recent-42')).toBeInTheDocument()
    expect(riApi.getLatestCompletedJob).not.toHaveBeenCalled()
  })

  it('falls back to the latest completed job from the API when storage is empty (refresh / new browser)', async () => {
    vi.mocked(riApi.getLatestCompletedJob).mockResolvedValue({
      job_id: 'job-from-db-7',
      type: 'agent3',
      status: 'completed',
      total: 3,
      succeeded: 3,
      failed: 0,
      error: null,
      created_at: '2026-12-09T00:00:00Z',
      finished_at: '2026-12-09T00:01:00Z',
      is_demo: false,
    })

    renderWithProviders(
      <Routes>
        <Route path="/results" element={<ResultsIndexPage />} />
        <Route path="/results/:jobId" element={<TargetJobSpy />} />
      </Routes>,
      { initialEntries: ['/results'] },
    )

    expect(await screen.findByText('opened results for job-from-db-7')).toBeInTheDocument()
  })

  it('shows a clear empty state with a link to Upload & Analyse when no completed job exists', async () => {
    vi.mocked(riApi.getLatestCompletedJob).mockRejectedValue({ status: 404, message: 'Not found' })
    renderWithProviders(<ResultsIndexPage />, { initialEntries: ['/results'] })

    expect(
      await screen.findByRole('heading', { name: 'No previous analysis found' }),
    ).toBeInTheDocument()
    const uploadLink = screen.getByRole('link', { name: /Upload & Analyse/i })
    expect(uploadLink).toHaveAttribute('href', '/')
  })
})

