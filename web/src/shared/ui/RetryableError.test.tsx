import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { RetryableError } from '@/shared/ui/RetryableError'
import { renderWithProviders } from '@/test/renderWithProviders'

describe('RetryableError', () => {
  it('renders Retry button for 5xx and network errors and invokes onRetry', async () => {
    const user = userEvent.setup()
    const onRetry = vi.fn()

    renderWithProviders(
      <RetryableError
        title="Unable to load job"
        error={{ status: 503, message: 'Service unavailable' }}
        onRetry={onRetry}
      />,
    )

    expect(screen.getByText('Unable to load job')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Retry/i }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })

  it('hides Retry button on 4xx client errors', () => {
    renderWithProviders(
      <RetryableError
        title="Unable to load job"
        error={{ status: 404, message: 'Job not found' }}
        onRetry={vi.fn()}
      />,
    )
    expect(screen.getByText('Job not found')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Retry/i })).not.toBeInTheDocument()
  })
})
