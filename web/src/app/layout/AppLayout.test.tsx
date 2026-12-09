import { screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { AppLayout } from '@/app/layout/AppLayout'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/health', () => ({
  getHealth: vi.fn().mockResolvedValue({ status: 'ok', database: 'ok' }),
}))

describe('AppLayout', () => {
  it('uses short navigation labels that point to each page', () => {
    renderWithProviders(<AppLayout />)
    const nav = screen.getByRole('navigation', { name: 'Main navigation' })
    const links = Array.from(nav.querySelectorAll('a')).map((a) => [a.textContent, a.getAttribute('href')])
    expect(links).toEqual([
      ['Upload', '/'],
      ['AI Review', '/results'],
      ['AI Responses', '/responses'],
      ['Brand Profile', '/brands'],
    ])
  })

  it('highlights AI Review on nested /results/:jobId routes', () => {
    renderWithProviders(<AppLayout />, { initialEntries: ['/results/job-123'] })
    const aiReviewLink = screen.getByRole('link', { name: 'AI Review' })
    expect(aiReviewLink).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('link', { name: 'Upload' })).not.toHaveAttribute('aria-current', 'page')
  })

  it('links the brand title back to the start page', () => {
    renderWithProviders(<AppLayout />, { initialEntries: ['/brands'] })
    const home = screen.getByRole('link', { name: 'AI Review Intelligence' })
    expect(home).toHaveAttribute('href', '/')
  })
})
