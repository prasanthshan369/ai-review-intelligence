import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { getLastAnalysisJobId, setLastAnalysisJobId } from '@/features/jobs/lastJobStorage'
import { ResultsPage } from '@/features/results/ResultsPage'
import * as reviewIntelligenceApi from '@/shared/api/reviewIntelligence'
import type { JobResultsResponse, JobStatusResponse } from '@/shared/api/types'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/reviewIntelligence', () => ({
  getJob: vi.fn(),
  getJobResults: vi.fn(),
  downloadJobExcel: vi.fn(),
}))

function makeStatus(status: JobStatusResponse['status']): JobStatusResponse {
  return {
    job_id: 'job-123',
    type: 'agent3',
    status,
    total: 5,
    succeeded: status === 'completed' ? 4 : 0,
    failed: status === 'completed' ? 1 : 0,
    error: null,
    created_at: '2026-12-07T00:00:00Z',
    finished_at: status === 'completed' ? '2026-12-07T00:00:10Z' : null,
    is_demo: false,
  }
}

function makeResults(): JobResultsResponse {
  const analysis = (sentiment: 'Positive' | 'Negative') => ({
    overall_sentiment: sentiment,
    overall_confidence: 0.9,
    customer_experience: 'Visit summary',
    key_topics: ['food'],
    positive_aspects: [],
    negative_aspects: [],
    complaint_categories: [],
    customer_intent: 'Share review',
    ai_analysis: 'AI analysis',
  })

  return {
    total: 5,
    succeeded: 4,
    failed: 1,
    results: [
      { review_id: 'R1', status: 'Success', analysis: analysis('Positive'), attributes: [], processing_date: '2026-12-07T00:00:00Z' },
      { review_id: 'R2', status: 'Success', analysis: analysis('Positive'), attributes: [], processing_date: '2026-12-07T00:00:00Z' },
      { review_id: 'R3', status: 'Success', analysis: analysis('Positive'), attributes: [], processing_date: '2026-12-07T00:00:00Z' },
      { review_id: 'R4', status: 'Success', analysis: analysis('Negative'), attributes: [], processing_date: '2026-12-07T00:00:00Z' },
      { review_id: 'R5', status: 'Failed', analysis: null, attributes: [], error: 'Timeout', processing_date: '2026-12-07T00:00:00Z' },
    ],
    reviews: [
      { review_id: 'R1', business_name: 'Cafe North', star_rating: 5, review_text: 'Great!' },
      { review_id: 'R2', business_name: 'Cafe North', star_rating: 5, review_text: 'Awesome!' },
      { review_id: 'R3', business_name: 'Cafe North', star_rating: 4, review_text: 'Good.' },
      { review_id: 'R4', business_name: 'Cafe North', star_rating: 2, review_text: 'Slow.' },
      { review_id: 'R5', business_name: 'Cafe North', star_rating: 1, review_text: 'Error.' },
    ],
    attribute_importance: [],
    recurring_positive: [],
    recurring_negative: [],
  }
}

describe('ResultsPage', () => {
  afterEach(() => {
    window.localStorage.clear()
    vi.resetAllMocks()
  })

  it('does not call getJobResults while job is still running', async () => {
    vi.mocked(reviewIntelligenceApi.getJob).mockResolvedValue(makeStatus('running'))

    renderWithProviders(<ResultsPage />, {
      routePath: '/results/:jobId',
      initialEntries: ['/results/job-123'],
    })

    expect(await screen.findByText(/Analyzing 5 reviews/i)).toBeInTheDocument()
    expect(reviewIntelligenceApi.getJobResults).not.toHaveBeenCalled()
  })

  it('fetches results once completed and renders summary metrics', async () => {
    vi.mocked(reviewIntelligenceApi.getJob).mockResolvedValue(makeStatus('completed'))
    vi.mocked(reviewIntelligenceApi.getJobResults).mockResolvedValue(makeResults())

    renderWithProviders(<ResultsPage />, {
      routePath: '/results/:jobId',
      initialEntries: ['/results/job-123'],
    })

    await waitFor(() => {
      expect(reviewIntelligenceApi.getJobResults).toHaveBeenCalledTimes(1)
    })
    expect(reviewIntelligenceApi.getJobResults).toHaveBeenCalledWith('job-123')

    expect(await screen.findByText('Total reviews')).toBeInTheDocument()
    expect(screen.getByText('75%')).toBeInTheDocument()
    expect(screen.getByText('25%')).toBeInTheDocument()
    expect(screen.getByText('3 reviews')).toBeInTheDocument()
    expect(screen.getByText('1 reviews')).toBeInTheDocument()
  })

  it('persists job ID and renders a prominent Next step CTA for Generate replies when completed', async () => {
    vi.mocked(reviewIntelligenceApi.getJob).mockResolvedValue(makeStatus('completed'))
    vi.mocked(reviewIntelligenceApi.getJobResults).mockResolvedValue(makeResults())

    renderWithProviders(<ResultsPage />, {
      routePath: '/results/:jobId',
      initialEntries: ['/results/job-123'],
    })

    const nextStepRegion = await screen.findByRole('region', { name: 'Next step' })
    expect(nextStepRegion).toBeInTheDocument()
    expect(within(nextStepRegion).getByText('Generate personalized AI replies')).toBeInTheDocument()
    expect(within(nextStepRegion).getByRole('button', { name: /Generate replies/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Back to upload/i })).toHaveAttribute('href', '/')
    expect(getLastAnalysisJobId()).toBe('job-123')
  })

  it('does not render Next step CTA while job is still running', async () => {
    vi.mocked(reviewIntelligenceApi.getJob).mockResolvedValue(makeStatus('running'))

    renderWithProviders(<ResultsPage />, {
      routePath: '/results/:jobId',
      initialEntries: ['/results/job-123'],
    })

    expect(await screen.findByText(/Analyzing 5 reviews/i)).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Next step' })).not.toBeInTheDocument()
  })

  it('labels sample-data jobs as simulated AI results', async () => {
    vi.mocked(reviewIntelligenceApi.getJob).mockResolvedValue({
      ...makeStatus('completed'),
      is_demo: true,
    })
    vi.mocked(reviewIntelligenceApi.getJobResults).mockResolvedValue(makeResults())
    renderWithProviders(<ResultsPage />, {
      routePath: '/results/:jobId',
      initialEntries: ['/results/job-123'],
    })
    expect(
      await screen.findByText('Demo data: simulated AI results, no live model'),
    ).toBeInTheDocument()
  })

  it('does not label normal jobs as demo data', async () => {
    vi.mocked(reviewIntelligenceApi.getJob).mockResolvedValue(makeStatus('completed'))
    vi.mocked(reviewIntelligenceApi.getJobResults).mockResolvedValue(makeResults())
    renderWithProviders(<ResultsPage />, {
      routePath: '/results/:jobId',
      initialEntries: ['/results/job-123'],
    })
    await screen.findByText('Total reviews')
    expect(screen.queryByText(/Demo data: simulated AI/)).toBeNull()
  })

  it('handles expired or unavailable job IDs gracefully and clears stale localStorage', async () => {
    setLastAnalysisJobId('job-expired')
    vi.mocked(reviewIntelligenceApi.getJob).mockRejectedValue({
      status: 404,
      message: 'Job not found',
    })

    renderWithProviders(<ResultsPage />, {
      routePath: '/results/:jobId',
      initialEntries: ['/results/job-expired'],
    })

    expect(
      await screen.findByRole('heading', { name: 'Analysis job unavailable or expired' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Upload & Analyse/i })).toHaveAttribute('href', '/')
    expect(getLastAnalysisJobId()).toBeNull()
  })

  it('does not persist an unavailable job ID into localStorage', async () => {
    vi.mocked(reviewIntelligenceApi.getJob).mockRejectedValue({
      status: 404,
      message: 'Job not found',
    })

    renderWithProviders(<ResultsPage />, {
      routePath: '/results/:jobId',
      initialEntries: ['/results/job-missing'],
    })

    await screen.findByRole('heading', { name: 'Analysis job unavailable or expired' })
    expect(getLastAnalysisJobId()).toBeNull()
  })
})
