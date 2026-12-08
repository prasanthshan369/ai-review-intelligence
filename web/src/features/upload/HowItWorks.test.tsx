import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { HowItWorks } from '@/features/upload/HowItWorks'
import { renderWithProviders } from '@/test/renderWithProviders'

describe('HowItWorks', () => {
  it('explains the three steps, the columns and links the sample workbook', () => {
    renderWithProviders(<HowItWorks />)
    expect(screen.getByText('Upload reviews')).toBeInTheDocument()
    expect(screen.getByText('Review analysis')).toBeInTheDocument()
    expect(screen.getByText('Replies & approvals')).toBeInTheDocument()
    expect(screen.getByText(/Review ID, Business Name, Brand Name/)).toBeInTheDocument()
    const link = screen.getByRole('link', { name: /Download sample workbook/ })
    expect(link).toHaveAttribute('href', '/samples/sample_reviews.xlsx')
  })
})
