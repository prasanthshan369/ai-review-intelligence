import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { EvidenceDrawer } from '@/features/results/EvidenceDrawer'
import type { ReviewRow } from '@/features/results/selectors'
import { renderWithProviders } from '@/test/renderWithProviders'

const successRow: ReviewRow = {
  review_id: 'R101',
  business_name: 'Cafe North',
  star_rating: 4,
  review_text: 'Great coffee, though wait time was slow.',
  reviewer_name: 'Asha',
  review_date: '2026-12-06',
  status: 'Success',
  sentiment: 'Mixed',
  confidence: 0.88,
  attributeCount: 1,
  error: null,
  result: {
    review_id: 'R101',
    status: 'Success',
    analysis: {
      overall_sentiment: 'Mixed',
      overall_confidence: 0.88,
      customer_experience: 'Liked drinks, disliked wait.',
      key_topics: ['coffee', 'wait time'],
      positive_aspects: ['great coffee'],
      negative_aspects: ['slow wait'],
      complaint_categories: ['Wait Time'],
      customer_intent: 'Faster queue',
      ai_analysis: 'Mixed feedback on drinks vs queue.',
    },
    attributes: [
      {
        attribute_id: 'coffee_quality',
        attribute: 'Coffee Quality',
        attribute_category: 'Restaurant / Hotel',
        sentiment: 'Positive',
        confidence: 0.92,
        customer_feedback: 'Praised coffee',
        evidence: 'Great coffee',
        is_new: false,
      },
    ],
    evidence_issues: [],
    recommended_improvement_areas: [],
    processing_date: '2026-12-07T00:00:00Z',
  },
}

const failedRow: ReviewRow = {
  review_id: 'R102',
  business_name: 'Cafe North',
  star_rating: 1,
  review_text: 'SIMULATE_LLM_FAIL',
  reviewer_name: null,
  review_date: null,
  status: 'Failed',
  sentiment: null,
  confidence: null,
  attributeCount: 0,
  error: 'LLMTimeoutError',
  result: {
    review_id: 'R102',
    status: 'Failed',
    analysis: null,
    attributes: [],
    evidence_issues: [],
    recommended_improvement_areas: [],
    processing_date: '2026-12-07T00:00:00Z',
    error: 'LLMTimeoutError',
  },
}

describe('EvidenceDrawer', () => {
  it('renders matched evidence inside <mark> and closes on Escape', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    renderWithProviders(<EvidenceDrawer row={successRow} onClose={onClose} />)

    const dialog = screen.getByRole('dialog')
    const mark = dialog.querySelector('mark')
    expect(mark).not.toBeNull()
    expect(mark).toHaveTextContent('Great coffee')

    await user.keyboard('{Escape}')
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('shows only the error for failed rows', () => {
    renderWithProviders(<EvidenceDrawer row={failedRow} onClose={vi.fn()} />)

    expect(screen.getByText('Analysis failed')).toBeInTheDocument()
    expect(screen.getByText('LLMTimeoutError')).toBeInTheDocument()
    expect(screen.queryByText('Overall Analysis')).not.toBeInTheDocument()
    expect(screen.queryByText(/Full review/i)).not.toBeInTheDocument()
  })

  it('lists configured attributes the review did not mention', () => {
    renderWithProviders(
      <EvidenceDrawer row={successRow} notMentioned={['Pricing', 'Ambience']} onClose={vi.fn()} />,
    )
    const section = screen.getByRole('region', { name: 'Not mentioned attributes' })
    expect(section).toHaveTextContent('Not mentioned (2) · no sentiment assumed')
    expect(section).toHaveTextContent('Pricing')
    expect(section).toHaveTextContent('Ambience')
  })

  it('hides the not-mentioned section when the list is empty', () => {
    renderWithProviders(<EvidenceDrawer row={successRow} onClose={vi.fn()} />)
    expect(screen.queryByRole('region', { name: 'Not mentioned attributes' })).toBeNull()
  })
})
