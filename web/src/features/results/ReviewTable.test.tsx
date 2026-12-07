import { screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ReviewTable } from '@/features/results/ReviewTable'
import type { ReviewRow } from '@/features/results/selectors'
import { renderWithProviders } from '@/test/renderWithProviders'

const sampleRows: ReviewRow[] = [
  {
    review_id: 'R1',
    business_name: 'Cafe North',
    star_rating: 5,
    review_text: 'Great coffee and friendly staff.',
    reviewer_name: 'Asha',
    review_date: '2026-12-06',
    status: 'Success',
    sentiment: 'Positive',
    confidence: 0.94,
    attributeCount: 1,
    error: null,
    result: {
      review_id: 'R1',
      status: 'Success',
      analysis: {
        overall_sentiment: 'Positive',
        overall_confidence: 0.94,
        customer_experience: 'Great coffee experience.',
        key_topics: ['coffee'],
        positive_aspects: ['friendly staff'],
        negative_aspects: [],
        complaint_categories: [],
        customer_intent: 'Share positive feedback',
        ai_analysis: 'Positive review.',
      },
      attributes: [],
      processing_date: '2026-12-07T00:00:00Z',
    },
  },
]

describe('ReviewTable', () => {
  it('renders sticky table header cells inside a keyboard-scrollable container', () => {
    renderWithProviders(<ReviewTable rows={sampleRows} onSelectRow={vi.fn()} />)

    const headers = screen.getAllByRole('columnheader')
    expect(headers.length).toBeGreaterThan(0)
    for (const header of headers) {
      expect(header).toHaveClass('sticky', 'top-0', 'bg-surface', 'z-10')
    }

    const scrollRegion = screen.getByLabelText('Reviews table')
    expect(scrollRegion).toHaveClass('overflow-auto')
    expect(scrollRegion).toHaveAttribute('tabindex', '0')
  })
})
